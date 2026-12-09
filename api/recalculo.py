"""Gancho de recálculo del modelo de riesgo y del plan.

Hasta que existan F1 (modelo) y F2 (plan) no hace nada. Se llama tras cada carga de datos
y tras cada cambio de parámetros; cuando F1/F2 existan, aquí se reejecutan y se recargan
resultados_riesgo y plan_prevencion.
"""
from __future__ import annotations


def recalcular(motivo: str) -> bool:
    """Devuelve True si se recalculó algo (siempre False por ahora)."""
    return False
