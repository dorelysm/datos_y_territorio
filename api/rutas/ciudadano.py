"""Cuentas de personas naturales (rol ciudadano) y alertas de riesgo simuladas (solo dentro de la aplicación)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.modelos import Inmueble, NotificacionCiudadana, PerfilCiudadano, RegistroCiudadano, Usuario, ahora
from api.recomendaciones import recomendaciones
from api.rutas.usuarios import _clave
from api.seguridad import get_settings_app, hashear_clave, ip_cliente, requiere_rol

router = APIRouter(prefix="/api/ciudadano", tags=["ciudadano"])
router_registro = APIRouter(prefix="/api/auth", tags=["auth"])
router_admin = APIRouter(prefix="/api/admin", tags=["administración"])

MAX_REGISTROS_POR_HORA = 5
NO_DISPONIBLE = "Ese nombre de usuario no está disponible."
TIPOS = {"inundacion": "inundación", "deslizamiento": "deslizamiento", "incendio_forestal": "incendio forestal"}
NIVELES = {"alta": "alta", "media": "media", "baja": "baja"}
solo_ciudadano = requiere_rol("ciudadano")
solo_admin = requiere_rol("administrador")


def _barrio_valido(db: Session, barrio: str) -> str:
    """Devuelve el barrio tal como está en los datos; 422 si no existe."""
    barrio = barrio.strip()
    existe = db.scalar(select(Inmueble.barrio).where(Inmueble.barrio == barrio).limit(1))
    if not barrio or existe is None:
        raise HTTPException(status_code=422, detail="Elige un barrio de la lista.")
    return existe


class RegistroEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")  # solo se crea el rol ciudadano: no se acepta `rol` ni otro campo
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(max_length=256)
    barrio: str = Field(min_length=1, max_length=100)
    acepta_aviso: bool
    acepta_notificaciones: bool = True

    _v = field_validator("password")(_clave)


@router_registro.post("/registro", status_code=201, summary="Crear una cuenta de ciudadano",
                      description="Rol requerido: ninguno (público). Crea una cuenta con rol ciudadano; exige "
                      "aceptar el aviso de privacidad y elegir un barrio existente. Clave de al menos 12 "
                      "caracteres. Límite de 5 registros por IP por hora (429 con Retry-After). No acepta "
                      "ningún campo de rol.")
def registro(datos: RegistroEntrada, request: Request, db: Session = Depends(get_db),
             settings: Settings = Depends(get_settings_app)):
    ip = ip_cliente(request, settings)
    desde = ahora() - timedelta(hours=1)
    donde = (RegistroCiudadano.ip == ip, RegistroCiudadano.fecha > desde)
    if (db.scalar(select(func.count()).select_from(RegistroCiudadano).where(*donde)) or 0) >= MAX_REGISTROS_POR_HORA:
        primero = db.scalar(select(func.min(RegistroCiudadano.fecha)).where(*donde))
        espera = max(1, int((primero + timedelta(hours=1) - ahora()).total_seconds())) if primero else 3600
        raise HTTPException(status_code=429, headers={"Retry-After": str(espera)},
                            detail=f"Hiciste demasiados registros. Espera {-(-espera // 60)} minuto(s) antes de volver a intentarlo.")
    # Cuenta cada intento (también los fallidos) para que el 409 no sirva para probar nombres sin límite.
    db.add(RegistroCiudadano(ip=ip))
    db.commit()
    if not datos.acepta_aviso:
        raise HTTPException(status_code=422, detail="Debes aceptar el aviso de privacidad para crear la cuenta.")
    barrio = _barrio_valido(db, datos.barrio)
    nombre = datos.username.lower()
    if db.scalar(select(Usuario.id).where(func.lower(Usuario.username) == nombre)):
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE)
    usuario = Usuario(username=nombre, rol="ciudadano", password_hash=hashear_clave(datos.password),
                      aviso_aceptado_en=ahora())
    db.add(usuario)
    try:
        db.flush()
        db.add(PerfilCiudadano(usuario_id=usuario.id, barrio=barrio,
                               acepta_notificaciones=datos.acepta_notificaciones))
        bitacora.registrar(db, "ciudadano_registro", usuario_id=usuario.id, objeto=nombre, ip=ip,
                           detalle=f"barrio={barrio}; notificaciones={datos.acepta_notificaciones}")
        db.commit()
    except IntegrityError as exc:  # carrera con otro registro del mismo nombre
        db.rollback()
        raise HTTPException(status_code=409, detail=NO_DISPONIBLE) from exc
    return {"username": usuario.username, "rol": usuario.rol}


# ---- Rutas del propio ciudadano ----------------------------------------------------------

class PerfilCambio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    barrio: str | None = Field(default=None, max_length=100)
    acepta_notificaciones: bool | None = None


def _perfil_salida(usuario: Usuario, perfil: PerfilCiudadano | None) -> dict:
    return {"username": usuario.username, "barrio": perfil.barrio if perfil else None,
            "acepta_notificaciones": bool(perfil.acepta_notificaciones) if perfil else False}


@router.get("/perfil", summary="Perfil del ciudadano",
            description="Rol requerido: ciudadano. Sin perfil guardado devuelve barrio nulo y alertas desactivadas.")
def perfil(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_ciudadano)):
    return _perfil_salida(usuario, db.get(PerfilCiudadano, usuario.id))


@router.put("/perfil", summary="Cambiar barrio o preferencia de alertas",
            description="Rol requerido: ciudadano. Exige X-CSRF-Token. Crea el perfil si no existía.")
def cambiar_perfil(datos: PerfilCambio, request: Request, db: Session = Depends(get_db),
                   usuario: Usuario = Depends(solo_ciudadano), settings: Settings = Depends(get_settings_app)):
    if datos.barrio is None and datos.acepta_notificaciones is None:
        raise HTTPException(status_code=422, detail="No hay cambios que aplicar.")
    barrio = _barrio_valido(db, datos.barrio) if datos.barrio is not None else None
    p = db.get(PerfilCiudadano, usuario.id)
    if p is None:
        p = PerfilCiudadano(usuario_id=usuario.id, barrio=None, acepta_notificaciones=False)
        db.add(p)
    if barrio is not None:
        p.barrio = barrio
    if datos.acepta_notificaciones is not None:
        p.acepta_notificaciones = datos.acepta_notificaciones
    bitacora.registrar(db, "ciudadano_perfil", usuario_id=usuario.id, objeto=usuario.username,
                       ip=ip_cliente(request, settings),
                       detalle=f"barrio={p.barrio}; notificaciones={p.acepta_notificaciones}")
    db.commit()
    return _perfil_salida(usuario, p)


class NotificacionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    creada_en: datetime
    barrio: str | None
    tipo_amenaza: str | None
    nivel_amenaza: str | None
    titulo: str
    mensaje: str
    simulada: bool
    leida_en: datetime | None


@router.get("/notificaciones", response_model=list[NotificacionSalida], summary="Mis alertas",
            description="Rol requerido: ciudadano. Solo las propias, las más nuevas primero (máximo 50). "
            "Son simulaciones: no se envía ningún mensaje real.")
def notificaciones(db: Session = Depends(get_db), usuario: Usuario = Depends(solo_ciudadano)):
    return db.scalars(select(NotificacionCiudadana).where(NotificacionCiudadana.usuario_id == usuario.id)
                      .order_by(NotificacionCiudadana.creada_en.desc(), NotificacionCiudadana.id.desc())
                      .limit(50)).all()


@router.post("/notificaciones/{id_notificacion}/leida", response_model=NotificacionSalida,
             summary="Marcar una alerta como leída",
             description="Rol requerido: ciudadano. Exige X-CSRF-Token. Solo alertas propias (404 si no).")
def marcar_leida(id_notificacion: int, db: Session = Depends(get_db), usuario: Usuario = Depends(solo_ciudadano)):
    n = db.get(NotificacionCiudadana, id_notificacion)
    if n is None or n.usuario_id != usuario.id:
        raise HTTPException(status_code=404, detail="Alerta no encontrada.")
    if n.leida_en is None:
        n.leida_en = ahora()
        db.commit()
    return n


# ---- Simulación (administrador) ----------------------------------------------------------

class SimulacionEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    barrio: str = Field(min_length=1, max_length=100)
    tipo_amenaza: Literal["inundacion", "deslizamiento", "incendio_forestal"]
    nivel_amenaza: Literal["alta", "media", "baja"]


@router_admin.post("/simular-alerta", summary="Simular una alerta para los ciudadanos de un barrio",
                   description="Rol requerido: administrador. Exige X-CSRF-Token. Crea una alerta dentro de la "
                   "aplicación para cada ciudadano activo del barrio que acepta alertas. Es una simulación: no "
                   "se envía ningún mensaje real.")
def simular_alerta(datos: SimulacionEntrada, request: Request, db: Session = Depends(get_db),
                   admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    barrio = _barrio_valido(db, datos.barrio)
    destinatarios = db.scalars(
        select(PerfilCiudadano.usuario_id).join(Usuario, Usuario.id == PerfilCiudadano.usuario_id)
        .where(PerfilCiudadano.barrio == barrio, PerfilCiudadano.acepta_notificaciones.is_(True),
               Usuario.activo.is_(True), Usuario.rol == "ciudadano")).all()
    texto_tipo = TIPOS[datos.tipo_amenaza]
    mensaje = " ".join([f"Amenaza {NIVELES[datos.nivel_amenaza]} por {texto_tipo} en {barrio}.",
                        *recomendaciones(datos.tipo_amenaza, datos.nivel_amenaza),
                        "Esto es una simulación: no se ha enviado ningún mensaje real."])
    titulo = f"SIMULACIÓN: alerta por {texto_tipo} en {barrio}"[:200]
    for uid in destinatarios:
        db.add(NotificacionCiudadana(usuario_id=uid, barrio=barrio, tipo_amenaza=datos.tipo_amenaza,
                                     nivel_amenaza=datos.nivel_amenaza, titulo=titulo, mensaje=mensaje,
                                     simulada=True))
    bitacora.registrar(db, "simular_alerta", usuario_id=admin.id, objeto=barrio, ip=ip_cliente(request, settings),
                       detalle=f"tipo={datos.tipo_amenaza}; nivel={datos.nivel_amenaza}; notificados={len(destinatarios)}")
    db.commit()
    return {"notificados": len(destinatarios)}
