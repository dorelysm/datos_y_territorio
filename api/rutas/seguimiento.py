"""Seguimiento por inmueble (FR-024): historial de estados con fecha y usuario."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_db
from api.modelos import Asignacion, Inmueble, PlanPrevencion, Seguimiento, Usuario
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api/inmuebles/{id_inmueble}/seguimiento", tags=["seguimiento"])

Estado = Literal["identificado", "visitado", "en intervención", "resuelto", "pendiente de concepto técnico"]
PENDIENTE = "pendiente de concepto técnico"


class SeguimientoEntrada(BaseModel):
    estado: Estado
    nota: str | None = Field(default=None, max_length=500)


class SeguimientoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    estado: str
    fecha: datetime
    usuario_id: int | None = None
    nota: str | None = None


class HistorialSalida(BaseModel):
    id_inmueble: str
    estado_actual: str | None = None
    historial: list[SeguimientoSalida]


def tecnico_asignado(db: Session, usuario: Usuario, id_inmueble: str) -> bool:
    """El técnico solo accede a inmuebles de las zonas que tiene asignadas."""
    return db.scalar(
        select(func.count()).select_from(Inmueble).join(Asignacion, Asignacion.id_zona == Inmueble.id_zona)
        .where(Inmueble.id_inmueble == id_inmueble, Asignacion.usuario_id == usuario.id)) > 0


def _acceso(db: Session, usuario: Usuario, id_inmueble: str) -> Inmueble:
    inm = db.get(Inmueble, id_inmueble)
    if usuario.rol == "tecnico" and not tecnico_asignado(db, usuario, id_inmueble):
        raise HTTPException(status_code=403, detail="Tu rol no tiene acceso a este recurso.")
    if inm is None:
        raise HTTPException(status_code=404, detail="Inmueble no encontrado.")
    return inm


ROLES_SEGUIMIENTO = requiere_rol("analista", "administrador", "tecnico")


@router.get("", response_model=HistorialSalida, summary="Historial de seguimiento de un inmueble",
            description="Rol requerido: analista o administrador. El técnico solo si el inmueble le está "
            "asignado (de una zona que tenga asignada; si no, 403). El estado actual es la última entrada.")
def historial(id_inmueble: str, db: Session = Depends(get_db), usuario: Usuario = Depends(ROLES_SEGUIMIENTO)):
    _acceso(db, usuario, id_inmueble)
    filas = db.scalars(select(Seguimiento).where(Seguimiento.id_inmueble == id_inmueble)
                       .order_by(Seguimiento.fecha.desc(), Seguimiento.id.desc())).all()
    return HistorialSalida(id_inmueble=id_inmueble, estado_actual=filas[0].estado if filas else None,
                           historial=[SeguimientoSalida.model_validate(f) for f in filas])


@router.post("", response_model=SeguimientoSalida, status_code=201, summary="Registrar un estado de seguimiento",
             description="Rol requerido: analista o administrador (técnico solo con inmueble de una zona "
             "asignada). Exige X-CSRF-Token. «pendiente de concepto técnico» solo aplica si el "
             "plan indica reubicación para la zona del inmueble; responde 409 mientras el plan no exista.")
def registrar(id_inmueble: str, datos: SeguimientoEntrada, db: Session = Depends(get_db),
              usuario: Usuario = Depends(ROLES_SEGUIMIENTO)):
    inm = _acceso(db, usuario, id_inmueble)
    if datos.estado == PENDIENTE:
        if not db.scalar(select(func.count()).select_from(PlanPrevencion)):
            raise HTTPException(status_code=409, detail="Aún no calculado: todavía no se ha generado el plan.")
        reubica = db.scalar(select(func.count()).select_from(PlanPrevencion).where(
            PlanPrevencion.id_zona == inm.id_zona, func.lower(PlanPrevencion.medida).like("%reubic%")))
        if not reubica:
            raise HTTPException(status_code=422, detail="Ese estado solo aplica si el plan indica "
                                "reubicación para la zona del inmueble.")
    fila = Seguimiento(id_inmueble=id_inmueble, estado=datos.estado, nota=datos.nota, usuario_id=usuario.id)
    db.add(fila)
    db.commit()
    return fila
