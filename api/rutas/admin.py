"""Administración: bitácora (solo administrador)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_db
from api.modelos import Bitacora
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api/admin", tags=["administración"],
                   dependencies=[Depends(requiere_rol("administrador"))])


class EntradaBitacora(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    fecha: datetime
    usuario_id: int | None = None
    accion: str
    objeto: str | None = None
    ip: str | None = None
    detalle: str | None = None


class PaginaBitacora(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EntradaBitacora]


def _utc(fecha: datetime) -> datetime:
    """Las fechas sin zona horaria se interpretan como UTC."""
    return fecha.replace(tzinfo=timezone.utc) if fecha.tzinfo is None else fecha


@router.get("/bitacora", response_model=PaginaBitacora, summary="Consultar la bitácora",
            description="Rol requerido: administrador. Paginada, de la más reciente a la más antigua; "
            "filtros por fecha (desde, hasta), usuario_id y tipo (accion).")
def bitacora(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
             desde: datetime | None = None, hasta: datetime | None = None,
             usuario_id: int | None = None, tipo: str | None = None):
    filtros = []
    if desde:
        filtros.append(Bitacora.fecha >= _utc(desde))
    if hasta:
        filtros.append(Bitacora.fecha <= _utc(hasta))
    if usuario_id is not None:
        filtros.append(Bitacora.usuario_id == usuario_id)
    if tipo:
        filtros.append(Bitacora.accion == tipo)
    total = db.scalar(select(func.count()).select_from(Bitacora).where(*filtros)) or 0
    items = db.scalars(select(Bitacora).where(*filtros).order_by(Bitacora.fecha.desc(), Bitacora.id.desc())
                       .limit(limit).offset(offset)).all()
    return PaginaBitacora(total=total, limit=limit, offset=offset, items=items)
