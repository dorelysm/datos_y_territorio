"""Carga idempotente de data/processed a la base de datos.

Uso:  python -m api.carga [--dir data/processed]

Requiere DATABASE_URL y DATA_ENCRYPTION_KEY en el entorno (o en .env). Se puede repetir:
zonas, inmuebles, población y hogares se actualizan por clave; las demás tablas se reemplazan.
Los hogares se guardan cifrados (Fernet). resultados_riesgo.csv y plan_prevencion.csv se cargan
solo si existen en el directorio.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path

from geoalchemy2.shape import from_shape
from geoalchemy2.elements import WKTElement
from shapely.geometry import shape
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy import Boolean, Date, DateTime, Float, Integer, BigInteger, delete
from sqlalchemy.orm import Session

from api import modelos as m
from api.config import RAIZ, Settings, get_settings
from api.db import crear_esquema, crear_fabrica, crear_motor
from api.seguridad import cifrar, crear_fernet

DIR_PROCESADOS = RAIZ / "data" / "processed"
CLAVE_PLAN_DESACTUALIZADO = "plan_desactualizado"  # el plan se calculó con resultados anteriores (hasta que F2 lo recalcule)
CLAVE_DESACTUALIZADO = "resultados_desactualizados"  # fila de `parametros`: existe si los resultados están obsoletos


def _convertir(valor: str, tipo):
    valor = valor.strip()
    if valor == "":
        return None
    if isinstance(tipo, Boolean):
        return valor.lower() == "true"
    if isinstance(tipo, (Integer, BigInteger)):
        return int(float(valor))
    if isinstance(tipo, Float):
        return float(valor)
    if isinstance(tipo, DateTime):
        return datetime.fromisoformat(valor)
    if isinstance(tipo, Date):
        return date.fromisoformat(valor)
    return valor


def _leer_csv(ruta: Path, modelo, extra: tuple[str, ...] = ()) -> list[dict]:
    """Lee un CSV y convierte cada columna al tipo de la columna del modelo (si existe)."""
    columnas = {c.name: c.type for c in modelo.__table__.columns}
    filas = []
    with ruta.open(encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            filas.append({
                k: (_convertir(v, columnas[k]) if k in columnas else (v.strip() or None))
                for k, v in fila.items() if k in columnas or k in extra
            })
    return filas


def _punto(fila: dict) -> WKTElement | None:
    lat, lon = fila.pop("latitud", None), fila.pop("longitud", None)
    if lat is None or lon is None:
        return None
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def _upsert(db: Session, modelo, filas: list[dict]) -> None:
    """INSERT ... ON CONFLICT DO UPDATE por la clave primaria, en una sola ida a la base."""
    if not filas:
        return
    claves = [c.name for c in modelo.__table__.primary_key.columns]
    ins = pg_insert(modelo)
    cambios = {c.name: ins.excluded[c.name] for c in modelo.__table__.columns if c.name not in claves}
    db.execute(ins.on_conflict_do_update(index_elements=claves, set_=cambios), filas)


def _cargar_zonas(db: Session, ruta: Path) -> tuple[int, int]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    db.execute(delete(m.Cauce))
    db.execute(delete(m.Zona))
    nz = nc = 0
    for feat in datos["features"]:
        p, geom = feat["properties"], from_shape(shape(feat["geometry"]), srid=4326)
        if p.get("elemento") == "cauce":
            db.add(m.Cauce(id_zona=p.get("id_zona"), nombre_zona=p.get("nombre_zona"),
                           tipo_amenaza=p.get("tipo_amenaza"), fuente=p.get("fuente"), geom=geom))
            nc += 1
        else:
            db.add(m.Zona(
                id_zona=p["id_zona"], nombre_zona=p.get("nombre_zona"),
                tipo_amenaza=p.get("tipo_amenaza"), fuente=p.get("fuente"),
                localidad=p.get("localidad"), barrios=p.get("barrios"),
                umbral_lluvia_mm_h=p.get("umbral_lluvia_mm_h"),
                nivel_amenaza=p.get("nivel_amenaza"), geom=geom))
            nz += 1
    db.flush()
    return nz, nc


def cargar(db: Session, settings: Settings, directorio: Path = DIR_PROCESADOS,
           origen: str = "api.carga", usuario_id: int | None = None,
           archivos: list[str] | None = None, confirmar: bool = True,
           raw: Path | None = None) -> dict[str, int]:
    """Carga los archivos de `directorio`. Devuelve los conteos por tabla.

    costos_referencia.csv se busca en `directorio` y, si no está, en `raw` (por defecto data/raw).
    Con confirmar=False no hace commit: el llamador confirma junto con otros cambios."""
    fernet = crear_fernet(settings)
    conteos: dict[str, int] = {}
    # Todo ocurre en la sesión `db` y se confirma una sola vez al final; si algo falla, se revierte.

    conteos["zonas"], conteos["cauces"] = _cargar_zonas(db, directorio / "zonas_amenaza.geojson")

    campos_poblacion = ("num_hogares", "num_personas", "menores_5", "adultos_mayores",
                        "personas_discapacidad")
    # (menores_5, adultos_mayores y personas_discapacidad se cifran; los demás quedan en claro)
    filas = _leer_csv(directorio / "inmuebles_limpios.csv", m.Inmueble, extra=("latitud", "longitud") + campos_poblacion)
    poblacion = m.PoblacionInmueble.__table__.columns
    poblacion = {k: poblacion[k] for k in ("num_hogares", "num_personas")} | {
        k: None for k in m.COLUMNAS_POBLACION_CIFRADAS}
    pobs = []
    for fila in filas:
        pob = {k: _convertir(str(fila.pop(k) or ""), poblacion[k].type)
               for k in campos_poblacion if k not in m.COLUMNAS_POBLACION_CIFRADAS}
        for k in m.COLUMNAS_POBLACION_CIFRADAS:
            pob[f"{k}_cifrado"] = cifrar(fernet, _convertir(str(fila.pop(k) or ""), Integer()))
        pobs.append({"id_inmueble": fila["id_inmueble"], **pob})
        fila["geom"] = _punto(fila)
    _upsert(db, m.Inmueble, filas)
    _upsert(db, m.PoblacionInmueble, pobs)
    conteos["inmuebles"] = len(filas)

    hogares = _leer_csv(directorio / "hogares_limpios.csv", m.Hogar, extra=m.COLUMNAS_HOGAR_CIFRADAS)
    for fila in hogares:
        for c in m.COLUMNAS_HOGAR_CIFRADAS:
            fila[f"{c}_cifrado"] = cifrar(fernet, fila.pop(c, None))
    _upsert(db, m.Hogar, hogares)
    conteos["hogares"] = len(hogares)

    for tabla, archivo, modelo in (
        ("eventos", "eventos_limpios.csv", m.Evento),
        ("estaciones_zonas", "estaciones_zonas.csv", m.EstacionZona),
        ("lluvia_horaria", "lluvia_horaria.csv", m.LluviaHoraria),
    ):
        db.execute(delete(modelo))
        extra = ("latitud", "longitud") if modelo is m.Evento else ()
        filas = _leer_csv(directorio / archivo, modelo, extra=extra)
        if modelo is m.Evento:
            for fila in filas:
                fila["geom"] = _punto(fila)
        db.add_all(modelo(**fila) for fila in filas)
        conteos[tabla] = len(filas)

    ruta_costos = directorio / "costos_referencia.csv"
    if not ruta_costos.exists():
        ruta_costos = (raw or RAIZ / "data" / "raw") / "costos_referencia.csv"
    if ruta_costos.exists():
        db.execute(delete(m.Costo))
        with ruta_costos.open(encoding="utf-8-sig", newline="") as f:
            costos = [m.Costo(medida=r["intervencion"].strip(), unidad=(r["unidad"] or "").strip() or None,
                              costo_unitario_cop=_convertir(r["costo_referencia_cop"], BigInteger()))
                      for r in csv.DictReader(f)]
        db.add_all(costos)
        conteos["costos"] = len(costos)

    for tabla, archivo, modelo in (
        ("resultados_riesgo", "resultados_riesgo.csv", m.ResultadoRiesgo),
        ("plan_prevencion", "plan_prevencion.csv", m.PlanPrevencion),
    ):
        ruta = directorio / archivo
        if ruta.exists():
            db.execute(delete(modelo))
            filas = _leer_csv(ruta, modelo)
            db.add_all(modelo(**fila) for fila in filas)
            conteos[tabla] = len(filas)
            if modelo is m.ResultadoRiesgo:  # resultados nuevos: ya no están desactualizados
                db.execute(delete(m.Parametro).where(m.Parametro.clave == CLAVE_DESACTUALIZADO))
            else:  # plan nuevo: vigente
                db.execute(delete(m.Parametro).where(m.Parametro.clave == CLAVE_PLAN_DESACTUALIZADO))

    detalle = {**conteos, "archivos": archivos} if archivos else conteos
    db.add(m.VersionDatos(origen=origen, usuario_id=usuario_id, detalle=detalle))
    if confirmar:
        db.commit()
    else:
        db.flush()
    return conteos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Carga data/processed a PostgreSQL/PostGIS.")
    ap.add_argument("--dir", type=Path, default=DIR_PROCESADOS)
    args = ap.parse_args(argv)
    settings = get_settings()
    motor = crear_motor(settings)
    crear_esquema(motor)
    with crear_fabrica(motor)() as db:
        conteos = cargar(db, settings, args.dir)
    for tabla, n in conteos.items():
        print(f"{tabla}: {n}")
    if "resultados_riesgo" not in conteos:  # sin resultados precalculados: se corre el modelo una vez
        from api import recalculo
        print("modelo de riesgo:", "calculado" if recalculo.ejecutar("carga inicial") else "no se pudo calcular")
    return 0


if __name__ == "__main__":
    sys.exit(main())
