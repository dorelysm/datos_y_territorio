"""Capas GeoJSON (EPSG:4326) con metadatos (IR-002)."""
from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.config import Settings
from api.db import get_db
from api.modelos import Cauce, Evento, Inmueble, ResultadoRiesgo, VersionDatos, Zona
from api.privacidad import ocultar
from api.seguridad import get_settings_app, requiere_rol

router = APIRouter(prefix="/api/capas", tags=["capas"])

FUENTE = "Territorio Previene: datos del reto Territorios Inteligentes (Tether Caribe Hack 2026), limpiados con pipeline/limpieza.py"
LICENCIA = "Datos sintéticos del reto; uso limitado al hackatón (licencia de redistribución por confirmar)"


def _coleccion(db: Session, nombre: str, nivel_agregacion: str, features: list[dict]) -> JSONResponse:
    fecha = db.scalar(select(func.max(VersionDatos.fecha)))
    cuerpo = {
        "type": "FeatureCollection", "name": nombre,
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "metadata": {"fuente": FUENTE, "fecha": (fecha.date() if fecha else date.today()).isoformat(),
                     "licencia": LICENCIA, "nivel_agregacion": nivel_agregacion},
        "features": features,
    }
    return JSONResponse(cuerpo, media_type="application/geo+json")


def _feature(geom_json: str, props: dict) -> dict:
    return {"type": "Feature", "properties": props, "geometry": json.loads(geom_json)}


@router.get("/zonas.geojson", summary="Capa de zonas de amenaza",
            description="Rol requerido: ninguno (público). Polígonos por zona y nivel; sin conteos.")
def zonas(db: Session = Depends(get_db)):
    filas = db.execute(select(Zona, func.ST_AsGeoJSON(Zona.geom)).order_by(Zona.id_zona, Zona.nivel_amenaza)).all()
    return _coleccion(db, "zonas", "zona", [_feature(g, {
        "id_zona": z.id_zona, "nombre_zona": z.nombre_zona, "tipo_amenaza": z.tipo_amenaza,
        "nivel_amenaza": z.nivel_amenaza, "localidad": z.localidad, "barrios": z.barrios,
        "umbral_lluvia_mm_h": z.umbral_lluvia_mm_h}) for z, g in filas])


@router.get("/cauces.geojson", summary="Capa de cauces",
            description="Rol requerido: ninguno (público).")
def cauces(db: Session = Depends(get_db)):
    filas = db.execute(select(Cauce, func.ST_AsGeoJSON(Cauce.geom)).order_by(Cauce.id)).all()
    return _coleccion(db, "cauces", "cauce", [_feature(g, {
        "id_zona": c.id_zona, "nombre_zona": c.nombre_zona, "tipo_amenaza": c.tipo_amenaza}) for c, g in filas])


@router.get("/eventos.geojson", summary="Capa de eventos históricos",
            description="Rol requerido: ninguno (público). Eventos con fecha, tipo, zona y barrio; la "
            "coordenada se redondea a 3 decimales (unos 100 m) y los conteos de viviendas y personas "
            "afectadas menores que MIN_PUBLIC_COUNT salen como «menos de N».")
def eventos(db: Session = Depends(get_db), settings: Settings = Depends(get_settings_app)):
    filas = db.execute(select(Evento, func.ST_X(Evento.geom), func.ST_Y(Evento.geom))
                       .order_by(Evento.fecha, Evento.id_evento)).all()
    m = settings.MIN_PUBLIC_COUNT
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 3), round(y, 3)]},
              "properties": {
                  "id_evento": e.id_evento, "fecha": e.fecha.isoformat() if e.fecha else None,
                  "tipo_evento": e.tipo_evento, "id_zona": e.id_zona, "barrio": e.barrio,
                  "viviendas_afectadas": ocultar(e.viviendas_afectadas, m),
                  "personas_afectadas": ocultar(e.personas_afectadas, m)}}
             for e, x, y in filas if x is not None]
    return _coleccion(db, "eventos", "evento (coordenada redondeada a ~100 m)", feats)


def _componente(v: float | None) -> int | None:
    return None if v is None else round(100 * v)


def _lista(texto: str | None) -> list[str]:
    try:
        v = json.loads(texto) if texto else []
    except ValueError:
        return []
    return [str(x) for x in v][:3] if isinstance(v, list) else []


@router.get("/inmuebles.geojson", summary="Capa de inmuebles",
            description="Rol requerido: analista o administrador. Puntos con atributos físicos y, si el modelo "
            "ya se calculó, los componentes del riesgo (amenaza, vuln_fisica, vuln_social, exposicion en 0 a 100), "
            "puntaje, nivel_riesgo y las 3 variables que más lo explican; sin datos de hogares ni de población.",
            dependencies=[Depends(requiere_rol("analista", "administrador"))])
def inmuebles(db: Session = Depends(get_db)):
    filas = db.execute(select(Inmueble, func.ST_AsGeoJSON(Inmueble.geom), ResultadoRiesgo)
                       .outerjoin(ResultadoRiesgo, ResultadoRiesgo.id_inmueble == Inmueble.id_inmueble)
                       .order_by(Inmueble.id_inmueble)).all()
    return _coleccion(db, "inmuebles", "inmueble", [_feature(g, {
        "id_inmueble": i.id_inmueble, "direccion_aprox": i.direccion_aprox, "barrio": i.barrio,
        "id_zona": i.id_zona, "tipo_amenaza": i.tipo_amenaza, "nivel_amenaza": i.nivel_amenaza,
        "uso": i.uso, "estado_estructural": i.estado_estructural, "dato_imputado": bool(i.dato_imputado),
        "puntaje": None if r is None or r.puntaje is None else round(r.puntaje, 1),
        "nivel_riesgo": r.nivel if r else None, "posicion": r.posicion if r else None,
        "amenaza": _componente(r.amenaza) if r else None, "vuln_fisica": _componente(r.vuln_fisica) if r else None,
        "vuln_social": _componente(r.vuln_social) if r else None, "exposicion": _componente(r.exposicion) if r else None,
        "top_variables": _lista(r.top_variables) if r else []}) for i, g, r in filas if g])
