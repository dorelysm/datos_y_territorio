"""Resultados de riesgo (DR-001) y plan de prevención (DR-002). 409 hasta que existan los CSV."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_db
from api.esquemas import PasoPlan, ResultadoSalida
from api.modelos import PlanPrevencion, ResultadoRiesgo
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api", tags=["resultados y plan"],
                   dependencies=[Depends(requiere_rol("analista", "administrador"))])

NO_CALCULADO = "Aún no calculado: todavía no se han cargado los resultados del modelo."


@router.get("/resultados", response_model=list[ResultadoSalida], summary="Resultados de riesgo por inmueble",
            description="Rol requerido: analista o administrador. Responde 409 si el modelo aún no se ha "
            "calculado. Ordenado por posición.")
def resultados(db: Session = Depends(get_db), limit: int = Query(100, ge=1, le=1000),
               offset: int = Query(0, ge=0)):
    if not db.scalar(select(func.count()).select_from(ResultadoRiesgo)):
        raise HTTPException(status_code=409, detail=NO_CALCULADO)
    return db.scalars(select(ResultadoRiesgo).order_by(ResultadoRiesgo.posicion)
                      .limit(limit).offset(offset)).all()


@router.get("/plan", response_model=list[PasoPlan], summary="Plan de prevención completo",
            description="Rol requerido: analista o administrador (el técnico nunca ve el plan completo). "
            "Responde 409 si el plan aún no se ha calculado.")
def plan(db: Session = Depends(get_db)):
    if not db.scalar(select(func.count()).select_from(PlanPrevencion)):
        raise HTTPException(status_code=409, detail="Aún no calculado: todavía no se ha generado el plan.")
    return db.scalars(select(PlanPrevencion).order_by(PlanPrevencion.orden)).all()
