"""Resultados de riesgo (DR-001) y plan de prevención (DR-002). 409 hasta que existan los CSV."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.db import get_db
from api.esquemas import PasoPlan, ResultadoSalida
from api.carga import CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO
from api.modelos import Parametro, PlanPrevencion, ResultadoRiesgo
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api", tags=["resultados y plan"],
                   dependencies=[Depends(requiere_rol("analista", "administrador"))])

DESACTUALIZADO = "Resultados desactualizados: los datos cambiaron desde el último cálculo; hay que recalcular."


def _verificar_vigente(db: Session, plan: bool = False) -> None:
    """409 si una carga de datos dejó obsoletos los resultados (y el plan, con plan=True) hasta que se recalculen.
    El plan además queda obsoleto cuando el modelo se recalcula y el plan aún no."""
    if db.get(Parametro, CLAVE_DESACTUALIZADO) is not None or (
            plan and db.get(Parametro, CLAVE_PLAN_DESACTUALIZADO) is not None):
        raise HTTPException(status_code=409, detail=DESACTUALIZADO)


NO_CALCULADO = "Aún no calculado: todavía no se han cargado los resultados del modelo."


@router.get("/resultados", response_model=list[ResultadoSalida], summary="Resultados de riesgo por inmueble",
            description="Rol requerido: analista o administrador. Responde 409 si el modelo aún no se ha "
            "calculado o si una carga de datos lo dejó desactualizado. Ordenado por posición.")
def resultados(db: Session = Depends(get_db), limit: int = Query(100, ge=1, le=1000),
               offset: int = Query(0, ge=0)):
    _verificar_vigente(db)
    if not db.scalar(select(func.count()).select_from(ResultadoRiesgo)):
        raise HTTPException(status_code=409, detail=NO_CALCULADO)
    return db.scalars(select(ResultadoRiesgo).order_by(ResultadoRiesgo.posicion, ResultadoRiesgo.id_inmueble)
                      .limit(limit).offset(offset)).all()


@router.get("/plan", response_model=list[PasoPlan], summary="Plan de prevención completo",
            description="Rol requerido: analista o administrador (el técnico nunca ve el plan completo). "
            "Responde 409 si el plan aún no se ha calculado.")
def plan(db: Session = Depends(get_db)):
    _verificar_vigente(db, plan=True)
    if not db.scalar(select(func.count()).select_from(PlanPrevencion)):
        raise HTTPException(status_code=409, detail="Aún no calculado: todavía no se ha generado el plan.")
    return db.scalars(select(PlanPrevencion).order_by(PlanPrevencion.orden)).all()


@router.get("/plan/resumen", summary="Resumen del plan: prioridad, meta de reducción y costos",
            description="Rol requerido: analista o administrador. Solo agregados (nunca datos de hogares): totales "
            "por medida, zonas en orden de prioridad, meta de reducción (total y por zona), costos (por medida, "
            "por zona, por persona protegida, mitigar vs. reubicar), indicadores de población vulnerable, reglas "
            "y supuestos. Responde 409 si el plan aún no se ha calculado.")
def resumen_plan(db: Session = Depends(get_db)):
    _verificar_vigente(db, plan=True)
    p = db.get(Parametro, "plan_meta")
    if p is None or not db.scalar(select(func.count()).select_from(PlanPrevencion)):
        raise HTTPException(status_code=409, detail="Aún no calculado: todavía no se ha generado el plan.")
    return p.valor
