"""Zonas de amenaza (sin geometría; las capas GeoJSON llegan en el bloque B)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_db
from api.esquemas import ZonaSalida
from api.modelos import Inmueble, Zona
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api/zonas", tags=["zonas"],
                   dependencies=[Depends(requiere_rol("analista", "administrador", "tecnico"))])


@router.get("", response_model=list[ZonaSalida], summary="Listar zonas de amenaza",
            description="Rol requerido: cualquier usuario con sesión (analista, administrador o técnico). "
            "Una fila por zona y nivel de amenaza, con el número de inmuebles; sin geometría ni datos de hogares.")
def listar(db: Session = Depends(get_db)):
    conteo = {(z, n): c for z, n, c in db.execute(select(Inmueble.id_zona, Inmueble.nivel_amenaza, func.count()).group_by(Inmueble.id_zona, Inmueble.nivel_amenaza)).all()}
    zonas = db.scalars(select(Zona).order_by(Zona.id_zona, Zona.nivel_amenaza)).all()
    return [ZonaSalida(id_zona=z.id_zona, nombre_zona=z.nombre_zona, tipo_amenaza=z.tipo_amenaza,
                       fuente=z.fuente, localidad=z.localidad, barrios=z.barrios,
                       umbral_lluvia_mm_h=z.umbral_lluvia_mm_h, nivel_amenaza=z.nivel_amenaza,
                       num_inmuebles=conteo.get((z.id_zona, z.nivel_amenaza), 0)) for z in zonas]
