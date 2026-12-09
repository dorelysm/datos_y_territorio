"""Gancho de recálculo del modelo de riesgo y del plan.

Hasta que existan F1 (modelo) y F2 (plan) no hace nada. Se llama tras cada carga de datos
y tras cada cambio de parámetros; cuando F1/F2 existan, aquí se reejecutan y se recargan
resultados_riesgo y plan_prevencion.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def recalcular(motivo: str) -> bool:
    """Devuelve True si se recalculó algo (siempre False por ahora)."""
    return False


def ejecutar(motivo: str) -> bool:
    """Llama al gancho sin propagar errores: un fallo del recálculo, ya confirmado el cambio, no debe dar 500.
    Las rutas deben llamarlo como `recalculo.ejecutar(...)` (por módulo) para poder sustituir el gancho."""
    try:
        return bool(recalcular(motivo))
    except Exception:
        logger.exception("Falló el recálculo (%s)", motivo)
        return False
