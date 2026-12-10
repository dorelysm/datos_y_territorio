"""Agregados del modelo de riesgo por zona para el diamante del analista (solo analista y administrador)."""
from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.db import get_db
from api.modelos import Inmueble, Parametro, ResultadoRiesgo, Zona
from api.seguridad import requiere_rol

router = APIRouter(prefix="/api/riesgo", tags=["riesgo"],
                   dependencies=[Depends(requiere_rol("analista", "administrador"))])

NIVELES = {"crítico": "critico", "alto": "alto", "medio": "medio", "bajo": "bajo"}


class ZonaRiesgo(BaseModel):
    id_zona: str
    nombre_zona: str | None = None
    tipo_amenaza: str | None = None
    num_inmuebles: int
    amenaza: int           # medias 0..100 de los cuatro componentes del diamante
    vuln_fisica: int
    vuln_social: int
    exposicion: int
    puntaje: float         # media 0..100
    niveles: dict[str, int]  # inmuebles por nivel: critico, alto, medio, bajo


@router.get("/zonas", response_model=list[ZonaRiesgo], summary="Riesgo medio por zona (diamante)",
            description="Rol requerido: analista o administrador. Por zona: media de amenaza, vulnerabilidad "
            "física, vulnerabilidad social y exposición (0 a 100), puntaje medio y número de inmuebles por "
            "nivel. Lista vacía si el modelo aún no se ha calculado. No es público: incluye vulnerabilidad social.")
def zonas(db: Session = Depends(get_db)):
    filas = db.execute(select(Inmueble.id_zona, ResultadoRiesgo)
                       .join(ResultadoRiesgo, ResultadoRiesgo.id_inmueble == Inmueble.id_inmueble)
                       .where(Inmueble.id_zona.is_not(None))).all()
    acum: dict[str, list] = defaultdict(list)
    for id_zona, r in filas:
        acum[id_zona].append(r)
    info = {}
    for z in db.scalars(select(Zona).order_by(Zona.id_zona, Zona.nivel_amenaza)).all():
        info.setdefault(z.id_zona, z)
    salida = []
    for id_zona in sorted(acum):
        rs, n = acum[id_zona], len(acum[id_zona])
        media = lambda campo: sum(getattr(r, campo) or 0 for r in rs) / n  # noqa: E731
        niveles = {v: 0 for v in NIVELES.values()}
        for r in rs:
            niveles[NIVELES.get(r.nivel, "bajo")] += 1
        z = info.get(id_zona)
        salida.append(ZonaRiesgo(
            id_zona=id_zona, nombre_zona=z.nombre_zona if z else None, tipo_amenaza=z.tipo_amenaza if z else None,
            num_inmuebles=n, amenaza=round(100 * media("amenaza")), vuln_fisica=round(100 * media("vuln_fisica")),
            vuln_social=round(100 * media("vuln_social")), exposicion=round(100 * media("exposicion")),
            puntaje=round(media("puntaje"), 1), niveles=niveles))
    return salida


@router.get("/modelo", summary="Umbrales y pesos vigentes del modelo",
            description="Rol requerido: analista o administrador. Umbrales de nivel (medio, alto, crítico) y pesos "
            "w1 y w2 de la última corrida, con su origen (calibrados o estimados, o fijados por el administrador) "
            "y la fecha. Valores nulos si el modelo aún no se ha calculado.")
def modelo(db: Session = Depends(get_db)):
    meta = db.get(Parametro, "modelo_meta")
    v = (meta.valor if meta else None) or {}
    return {"umbrales": v.get("umbrales"), "pesos": v.get("pesos"), "origen_umbrales": v.get("origen_umbrales"),
            "origen_pesos": (v.get("pesos") or {}).get("origen"), "fecha": v.get("fecha")}
