"""Gestión de usuarios (solo administrador)."""
from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.modelos import ROLES, Sesion, Usuario
from api.seguridad import get_settings_app, hashear_clave, ip_cliente, requiere_rol

router = APIRouter(prefix="/api/admin/usuarios", tags=["administración"])
solo_admin = requiere_rol("administrador")

MIN_CLAVE = 12


def _clave(v: str) -> str:
    if len(v) < MIN_CLAVE:
        raise ValueError(f"La clave debe tener al menos {MIN_CLAVE} caracteres.")
    return v


class UsuarioNuevo(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(max_length=256)
    rol: str

    _v = field_validator("password")(_clave)

    @field_validator("rol")
    @classmethod
    def _rol(cls, v: str) -> str:
        if v not in ROLES:
            raise ValueError(f"Rol no válido; use uno de: {', '.join(ROLES)}.")
        return v


class UsuarioCambio(BaseModel):
    rol: str | None = None
    activo: bool | None = None
    password: str | None = Field(default=None, max_length=256)

    @field_validator("password")
    @classmethod
    def _p(cls, v):
        return None if v is None else _clave(v)

    @field_validator("rol")
    @classmethod
    def _rol(cls, v):
        if v is not None and v not in ROLES:
            raise ValueError(f"Rol no válido; use uno de: {', '.join(ROLES)}.")
        return v


class UsuarioAdminSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    rol: str
    activo: bool
    aviso_aceptado_en: datetime | None = None
    creado_en: datetime


def _revocar_sesiones(db: Session, usuario_id: int) -> None:
    db.execute(update(Sesion).where(Sesion.usuario_id == usuario_id).values(revocada=True))


def _admins_activos(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Usuario)
                     .where(Usuario.rol == "administrador", Usuario.activo.is_(True))) or 0


@router.get("", response_model=list[UsuarioAdminSalida], summary="Listar usuarios",
            description="Rol requerido: administrador.")
def listar(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin),
           limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    return db.scalars(select(Usuario).order_by(Usuario.id).limit(limit).offset(offset)).all()


@router.post("", response_model=UsuarioAdminSalida, status_code=201, summary="Crear usuario",
             description="Rol requerido: administrador. Exige X-CSRF-Token. Clave de al menos 12 "
             "caracteres; el nombre de usuario es único sin distinguir mayúsculas.")
def crear(datos: UsuarioNuevo, request: Request, db: Session = Depends(get_db),
          admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    nombre = datos.username.lower()  # se guarda en minúsculas
    if db.scalar(select(Usuario.id).where(func.lower(Usuario.username) == nombre)):
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese nombre.")
    usuario = Usuario(username=nombre, rol=datos.rol, password_hash=hashear_clave(datos.password))
    db.add(usuario)
    bitacora.registrar(db, "usuario_crear", usuario_id=admin.id, objeto=nombre,
                       ip=ip_cliente(request, settings), detalle=f"rol={usuario.rol}")
    try:
        db.commit()  # el usuario y su entrada de bitácora se confirman juntos
    except IntegrityError as exc:  # carrera con otra creación del mismo nombre
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese nombre.") from exc
    return usuario


@router.patch("/{id_usuario}", response_model=UsuarioAdminSalida, summary="Modificar usuario",
              description="Rol requerido: administrador. Exige X-CSRF-Token. Cambia rol, activo o "
              "reinicia la clave. Desactivar o reiniciar la clave revoca sus sesiones. No se puede "
              "desactivar ni cambiar el rol de uno mismo, ni dejar el sistema sin administrador activo.")
def modificar(id_usuario: int, datos: UsuarioCambio, request: Request, db: Session = Depends(get_db),
              admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    usuario = db.get(Usuario, id_usuario)
    if usuario is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    if datos.rol is None and datos.activo is None and datos.password is None:
        raise HTTPException(status_code=422, detail="No hay cambios que aplicar.")
    pierde_admin = ((datos.rol is not None and datos.rol != "administrador")
                    or datos.activo is False) and usuario.rol == "administrador" and usuario.activo
    if usuario.id == admin.id and ((datos.activo is False) or (datos.rol not in (None, usuario.rol))):
        raise HTTPException(status_code=409, detail="No puedes desactivarte ni cambiar tu propio rol.")
    if pierde_admin and _admins_activos(db) <= 1:
        raise HTTPException(status_code=409, detail="Debe quedar al menos un administrador activo.")
    cambios = []
    if datos.rol is not None and datos.rol != usuario.rol:
        cambios.append(f"rol {usuario.rol}->{datos.rol}")
        usuario.rol = datos.rol
    if datos.activo is not None and datos.activo != usuario.activo:
        cambios.append(f"activo {usuario.activo}->{datos.activo}")
        usuario.activo = datos.activo
        if not datos.activo:
            _revocar_sesiones(db, usuario.id)
    if datos.password is not None:
        usuario.password_hash = hashear_clave(datos.password)
        _revocar_sesiones(db, usuario.id)
        cambios.append("clave reiniciada")
    bitacora.registrar(db, "usuario_modificar", usuario_id=admin.id, objeto=usuario.username,
                       ip=ip_cliente(request, settings), detalle="; ".join(cambios) or "sin cambios")
    db.commit()
    return usuario
