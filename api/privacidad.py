"""Regla única de privacidad para datos públicos (NFR-006, NFR-015)."""
from __future__ import annotations


def ocultar(cantidad: int | None, minimo: int) -> int | str:
    """Devuelve la cantidad, o el texto «menos de N» si es menor que `minimo` (incluye 0).

    Es el único lugar donde se decide qué conteos se ocultan: ningún endpoint público debe
    devolver un conteo sin pasar por aquí.
    """
    cantidad = cantidad or 0
    return cantidad if cantidad >= minimo else f"menos de {minimo}"
