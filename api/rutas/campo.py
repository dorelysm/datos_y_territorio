"""Trabajo de campo (F8): asignación de zonas a técnicos, lista de visitas e ingesta de visitas del nodo central."""
from __future__ import annotations

import hashlib
import hmac
import re
import uuid
from datetime import datetime, timezone
from typing import Any, get_args

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import bitacora, recalculo
from api.carga import CLAVE_DESACTUALIZADO
from api.config import Settings
from api.db import get_db
from api.modelos import Asignacion, Inmueble, Parametro, Seguimiento, Usuario, Visita, Zona, ahora
from api.rutas.seguimiento import Estado
from api.seguridad import get_settings_app, ip_cliente, requiere_rol

router_asignaciones = APIRouter(prefix="/api/admin/asignaciones", tags=["campo"])
router = APIRouter(prefix="/api/campo", tags=["campo"])
solo_admin = requiere_rol("administrador")
solo_tecnico = requiere_rol("tecnico")

ESTADOS_SEGUIMIENTO = list(get_args(Estado))
MAX_LOTE = 200
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


# ---- Asignaciones (administrador) -----------------------------------------------------------

class AsignacionNueva(BaseModel):
    usuario_id: int
    id_zona: str = Field(min_length=1, max_length=20)


class AsignacionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    usuario_id: int
    username: str | None = None
    id_zona: str
    creado_en: datetime
    creado_por: int | None = None


def _salida(a: Asignacion, username: str | None) -> AsignacionSalida:
    return AsignacionSalida(id=a.id, usuario_id=a.usuario_id, username=username, id_zona=a.id_zona,
                            creado_en=a.creado_en, creado_por=a.creado_por)


@router_asignaciones.get("", response_model=list[AsignacionSalida], summary="Listar asignaciones de zonas",
                         description="Rol requerido: administrador. Zonas asignadas a cada técnico.")
def listar_asignaciones(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    filas = db.execute(select(Asignacion, Usuario.username).join(Usuario, Usuario.id == Asignacion.usuario_id)
                       .order_by(Asignacion.id)).all()
    return [_salida(a, u) for a, u in filas]


@router_asignaciones.post("", response_model=AsignacionSalida, status_code=201,
                          summary="Asignar una zona a un técnico",
                          description="Rol requerido: administrador. Exige X-CSRF-Token. El usuario debe tener "
                          "rol técnico y la zona debe existir. 409 si ya está asignada.")
def asignar(datos: AsignacionNueva, request: Request, db: Session = Depends(get_db),
            admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    tecnico = db.get(Usuario, datos.usuario_id)
    if tecnico is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if tecnico.rol != "tecnico":
        raise HTTPException(status_code=422, detail="Solo se pueden asignar zonas a usuarios con rol técnico.")
    if not db.scalar(select(func.count()).select_from(Zona).where(Zona.id_zona == datos.id_zona)):
        raise HTTPException(status_code=422, detail="La zona indicada no existe.")
    if db.scalar(select(Asignacion.id).where(Asignacion.usuario_id == tecnico.id,
                                             Asignacion.id_zona == datos.id_zona)):
        raise HTTPException(status_code=409, detail="Esa zona ya está asignada a ese técnico.")
    fila = Asignacion(usuario_id=tecnico.id, id_zona=datos.id_zona, creado_por=admin.id)
    db.add(fila)
    bitacora.registrar(db, "asignacion_crear", usuario_id=admin.id, objeto=tecnico.username,
                       ip=ip_cliente(request, settings), detalle=f"zona={datos.id_zona}")
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Esa zona ya está asignada a ese técnico.") from exc
    return _salida(fila, tecnico.username)


@router_asignaciones.delete("/{id_asignacion}", status_code=204, summary="Quitar una asignación",
                            description="Rol requerido: administrador. Exige X-CSRF-Token.")
def quitar(id_asignacion: int, request: Request, db: Session = Depends(get_db),
           admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    fila = db.get(Asignacion, id_asignacion)
    if fila is None:
        raise HTTPException(status_code=404, detail="Asignación no encontrada.")
    bitacora.registrar(db, "asignacion_quitar", usuario_id=admin.id, objeto=str(fila.usuario_id),
                       ip=ip_cliente(request, settings), detalle=f"zona={fila.id_zona}")
    db.delete(fila)
    db.commit()


# ---- Lista de visitas del técnico -------------------------------------------------------------

class InmuebleCampo(BaseModel):
    id_inmueble: str
    direccion_aprox: str | None = None
    barrio: str | None = None
    id_zona: str | None = None
    tipo_amenaza: str | None = None
    nivel_amenaza: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    material_predominante: str | None = None
    estado_estructural: str | None = None
    tipo_ocupacion: str | None = None
    construccion_nueva: bool | None = None
    sin_visita: bool | None = None
    dato_imputado: bool | None = None
    fecha_ultima_visita: str | None = None


class ListasCerradas(BaseModel):
    material_predominante: list[str]
    estado_estructural: list[str]
    tipo_ocupacion: list[str]
    estado_seguimiento: list[str]


class ListaCampo(BaseModel):
    inmuebles: list[InmuebleCampo]
    listas: ListasCerradas


def listas_cerradas(db: Session) -> ListasCerradas:
    """Valores permitidos: los distintos valores presentes en los datos (más los estados de seguimiento)."""
    def distintos(col):
        return sorted(v for v in db.scalars(select(col).where(col.is_not(None)).distinct()).all() if v)
    return ListasCerradas(material_predominante=distintos(Inmueble.material_predominante),
                          estado_estructural=distintos(Inmueble.estado_estructural),
                          tipo_ocupacion=distintos(Inmueble.tipo_ocupacion),
                          estado_seguimiento=ESTADOS_SEGUIMIENTO)


@router.get("/mi-lista", response_model=ListaCampo, summary="Lista de visitas del técnico",
            description="Rol requerido: técnico. Inmuebles de sus zonas asignadas, solo datos físicos (nunca "
            "población ni hogares). Orden: construcción nueva sin visita, dato imputado, amenaza alta y el "
            "resto; desempate por id_inmueble. Incluye las listas cerradas del formulario de visita.")
def mi_lista(db: Session = Depends(get_db), tecnico: Usuario = Depends(solo_tecnico)):
    zonas = select(Asignacion.id_zona).where(Asignacion.usuario_id == tecnico.id)
    prioridad = case(
        (func.coalesce(Inmueble.construccion_nueva, False) & func.coalesce(Inmueble.sin_visita, False), 0),
        (func.coalesce(Inmueble.dato_imputado, False), 1),
        (func.lower(func.coalesce(Inmueble.nivel_amenaza, "")) == "alta", 2),
        else_=3)
    filas = db.execute(
        select(Inmueble, func.ST_Y(Inmueble.geom), func.ST_X(Inmueble.geom))
        .where(Inmueble.id_zona.in_(zonas)).order_by(prioridad, Inmueble.id_inmueble)).all()
    return ListaCampo(
        inmuebles=[InmuebleCampo(
            id_inmueble=i.id_inmueble, direccion_aprox=i.direccion_aprox, barrio=i.barrio, id_zona=i.id_zona,
            tipo_amenaza=i.tipo_amenaza, nivel_amenaza=i.nivel_amenaza, latitud=lat, longitud=lon,
            material_predominante=i.material_predominante, estado_estructural=i.estado_estructural,
            tipo_ocupacion=i.tipo_ocupacion, construccion_nueva=i.construccion_nueva, sin_visita=i.sin_visita,
            dato_imputado=i.dato_imputado,
            fecha_ultima_visita=i.fecha_ultima_visita.isoformat() if i.fecha_ultima_visita else None)
            for i, lat, lon in filas],
        listas=listas_cerradas(db))


# ---- Ingesta de visitas (nodo central) ----------------------------------------------------------

class VisitaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id_visita: uuid.UUID
    version: int = Field(ge=1, le=1_000_000)
    id_inmueble: str = Field(min_length=1, max_length=20)
    tecnico: str = Field(min_length=1, max_length=60)
    fecha_hora: datetime
    latitud: float | None = Field(default=None, ge=-90, le=90)
    longitud: float | None = Field(default=None, ge=-180, le=180)
    material_predominante: str = Field(min_length=1, max_length=60)
    estado_estructural: str = Field(min_length=1, max_length=20)
    tipo_ocupacion: str = Field(min_length=1, max_length=40)
    estado_seguimiento: Estado
    observaciones: str | None = Field(default=None, max_length=1000)
    tiene_foto: bool = False
    foto_sha256: str | None = None

    @field_validator("fecha_hora")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("fecha_hora debe incluir zona horaria (UTC).")
        return v.astimezone(timezone.utc)

    @field_validator("foto_sha256")
    @classmethod
    def _sha(cls, v):
        if v is not None and not _SHA256.match(v.lower()):
            raise ValueError("foto_sha256 debe ser un SHA-256 en hexadecimal.")
        return v and v.lower()


class LoteVisitas(BaseModel):
    visitas: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_LOTE)


class ResultadoVisita(BaseModel):
    id_visita: str | None = None
    version: int | None = None
    estado: str  # aceptada | duplicada | rechazada
    motivo: str | None = None


class ResultadoLote(BaseModel):
    aceptadas: int
    duplicadas: int
    rechazadas: int
    resultados: list[ResultadoVisita]


def _hash(texto: str) -> bytes:
    return hashlib.sha256(texto.encode("utf-8")).digest()


def token_campo(request: Request, x_campo_token: str | None = Header(default=None),
                settings: Settings = Depends(get_settings_app)) -> None:
    """Autentica al nodo central: SHA-256 del token enviado contra el del ajuste, en tiempo constante."""
    if not settings.CAMPO_INGEST_TOKEN:
        raise HTTPException(status_code=503, detail="La ingesta de visitas de campo no está configurada.")
    if not x_campo_token or not hmac.compare_digest(_hash(x_campo_token), _hash(settings.CAMPO_INGEST_TOKEN)):
        raise HTTPException(status_code=401, detail="Token de campo no válido.")


def _rechazo(raw: dict, motivo: str) -> ResultadoVisita:
    version = raw.get("version")
    return ResultadoVisita(id_visita=str(raw.get("id_visita"))[:64] if raw.get("id_visita") is not None else None,
                           version=version if isinstance(version, int) and not isinstance(version, bool) else None,
                           estado="rechazada", motivo=motivo)


@router.post("/visitas", response_model=ResultadoLote, summary="Recibir un lote de visitas de campo",
             description="Rol requerido: ninguno (sin sesión); autenticado solo con la cabecera X-Campo-Token (token de servicio del nodo central); "
             "sin CSRF. 503 si la ingesta no está configurada. Hasta 200 versiones por lote. "
             "Idempotente por (id_visita, version): los repetidos se informan como duplicados. Cada versión "
             "nueva actualiza los campos físicos del inmueble, agrega un seguimiento y deja los resultados "
             "como desactualizados; el recálculo se invoca una vez por lote.")
def ingestar(lote: LoteVisitas, request: Request, db: Session = Depends(get_db),
             _: None = Depends(token_campo), settings: Settings = Depends(get_settings_app)):
    permitidas = listas_cerradas(db)
    resultados: list[ResultadoVisita] = []
    n_ok = n_dup = n_rech = 0
    for raw in lote.visitas:
        try:
            v = VisitaEntrada.model_validate(raw)
        except ValidationError as exc:
            e = exc.errors()[0]
            resultados.append(_rechazo(raw, f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}"[:300]))
            n_rech += 1
            continue
        for campo, valores in (("material_predominante", permitidas.material_predominante),
                               ("estado_estructural", permitidas.estado_estructural),
                               ("tipo_ocupacion", permitidas.tipo_ocupacion)):
            if getattr(v, campo) not in valores:
                resultados.append(_rechazo(raw, f"{campo}: valor fuera de la lista cerrada."))
                n_rech += 1
                break
        else:
            if v.tiene_foto and not v.foto_sha256:
                resultados.append(_rechazo(raw, "foto_sha256: obligatorio si tiene_foto es verdadero."))
                n_rech += 1
                continue
            inm = db.get(Inmueble, v.id_inmueble)
            if inm is None:
                resultados.append(_rechazo(raw, "id_inmueble: inmueble desconocido."))
                n_rech += 1
                continue
            ident = ResultadoVisita(id_visita=str(v.id_visita), version=v.version, estado="aceptada")
            if db.scalar(select(Visita.id).where(Visita.id_visita == v.id_visita, Visita.version == v.version)):
                ident.estado = "duplicada"
                resultados.append(ident)
                n_dup += 1
                continue
            maxima = db.scalar(select(func.max(Visita.version)).where(Visita.id_visita == v.id_visita))
            try:
                with db.begin_nested():
                    db.add(Visita(
                        id_visita=v.id_visita, version=v.version, id_inmueble=v.id_inmueble, tecnico=v.tecnico,
                        fecha_hora=v.fecha_hora, latitud=v.latitud, longitud=v.longitud,
                        material_predominante=v.material_predominante, estado_estructural=v.estado_estructural,
                        tipo_ocupacion=v.tipo_ocupacion, estado_seguimiento=v.estado_seguimiento,
                        observaciones=v.observaciones, tiene_foto=v.tiene_foto,
                        foto_sha256=v.foto_sha256 if v.tiene_foto else None))
                    db.flush()
            except IntegrityError:  # carrera con otro lote idéntico
                ident.estado = "duplicada"
                resultados.append(ident)
                n_dup += 1
                continue
            if maxima is None or v.version > maxima:  # solo la última versión modifica el inmueble
                inm.material_predominante = v.material_predominante
                inm.estado_estructural = v.estado_estructural
                inm.tipo_ocupacion = v.tipo_ocupacion
                inm.fecha_ultima_visita = v.fecha_hora.date()
                inm.sin_visita = False
                tecnico = db.scalar(select(Usuario).where(func.lower(Usuario.username) == v.tecnico.lower(),
                                                          Usuario.rol == "tecnico"))
                db.add(Seguimiento(id_inmueble=inm.id_inmueble, estado=v.estado_seguimiento,
                                   usuario_id=tecnico.id if tecnico else None,
                                   nota=f"Visita de campo {v.id_visita}"))
            resultados.append(ident)
            n_ok += 1
    if n_ok:
        db.merge(Parametro(clave=CLAVE_DESACTUALIZADO, valor={"desde": ahora().isoformat()}))
    bitacora.registrar(db, "campo_ingesta", objeto=f"lote de {len(lote.visitas)} visitas",
                       ip=ip_cliente(request, settings),
                       detalle=f"aceptadas={n_ok}; duplicadas={n_dup}; rechazadas={n_rech}")
    db.commit()
    if n_ok:
        recalculo.ejecutar("visitas de campo")
    return ResultadoLote(aceptadas=n_ok, duplicadas=n_dup, rechazadas=n_rech, resultados=resultados)
