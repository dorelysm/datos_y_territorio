"""Limpieza y preprocesamiento de los datos del reto (FR-001 a FR-008).

Uso:
    python -m pipeline.limpieza [--raw data/raw] [--out data/processed]
        [--docs docs | --sin-docs] [--fecha-referencia AAAA-MM-DD]

La fecha de referencia (para marcar eventos con fecha futura) es una constante
fija, FECHA_REFERENCIA = 2026-12-09 (fecha del hackatón), y no el reloj del
sistema; así, repetir la corrida da una salida idéntica byte a byte. El reporte
indica esa fecha y no incluye marca de tiempo de generación.

Cada paso es una funcion pura que recibe DataFrames y devuelve
``(DataFrame, entrada_de_reporte)``. La entrada de reporte es un dict con las
llaves ``seccion``, ``cantidad``, ``ids``, ``tratamiento`` y, opcionalmente,
``detalle``.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
FECHA_REFERENCIA = date(2026, 12, 9)
LAT_MIN, LAT_MAX = 10.8, 11.1
CRS_METROS = "EPSG:9377"
TOLERANCIA_BORDE_M = 1.0

ESQUEMA = {
    "inmuebles.csv": [
        "id_inmueble", "codigo_predial", "direccion_aprox", "barrio", "localidad",
        "latitud", "longitud", "id_zona", "tipo_amenaza", "fuente_amenaza",
        "nivel_amenaza", "distancia_cauce_m", "distancia_vegetacion_m",
        "pendiente_terreno_pct", "uso", "estrato", "tipo_ocupacion",
        "material_predominante", "num_pisos", "anio_construccion_aprox",
        "estado_estructural", "area_construida_m2", "tiene_alcantarillado",
        "tiene_muro_contencion", "eventos_previos", "fecha_ultimo_evento",
        "num_hogares", "num_personas", "menores_5", "adultos_mayores",
        "personas_discapacidad", "avaluo_catastral_cop", "fecha_ultima_visita",
    ],
    "hogares.csv": [
        "id_hogar", "id_inmueble", "num_personas", "menores_5", "adultos_mayores",
        "personas_discapacidad", "jefe_hogar_sexo", "jefe_hogar_rango_edad",
        "grupo_sisben", "tenencia", "canal_contacto_preferido",
        "telefono_enmascarado", "acepta_notificaciones",
    ],
    "eventos_historicos.csv": [
        "id_evento", "fecha", "tipo_evento", "id_zona", "barrio", "latitud",
        "longitud", "lluvia_mm_24h", "viviendas_afectadas", "viviendas_destruidas",
        "personas_afectadas", "personas_heridas", "atendido_por",
    ],
    "estaciones_lluvia.csv": [
        "id_estacion", "nombre", "latitud", "longitud", "zonas_cubiertas",
    ],
    "lluvia_horaria_sep2026.csv": ["id_estacion", "fecha_hora", "lluvia_mm"],
    "costos_referencia.csv": ["intervencion", "unidad", "costo_referencia_cop"],
}
ESQUEMA_GEOJSON = [
    "id_zona", "nombre_zona", "tipo_amenaza", "fuente", "localidad", "barrios",
    "umbral_lluvia_mm_h", "nivel_amenaza", "elemento",
]
ARCHIVO_GEOJSON = "zonas_amenaza.geojson"

# Orden de vulnerabilidad (idea.md, subponderaciones de VF): mayor = mas vulnerable.
VULNERABILIDAD = {
    "material_predominante": {
        "Bloque/concreto": 0.0, "Mixto": 0.5, "Bahareque": 0.7,
        "Madera": 0.8, "Materiales recuperados": 1.0,
    },
    "estado_estructural": {"Bueno": 0.0, "Regular": 0.5, "Malo": 1.0},
}


class EsquemaError(ValueError):
    """Falta un archivo o una columna esperada."""


# ---------------------------------------------------------------- utilidades
def _entrada(seccion, cantidad, ids, tratamiento, detalle=None):
    return {
        "seccion": seccion,
        "cantidad": int(cantidad),
        "ids": [str(i) for i in ids],
        "tratamiento": tratamiento,
        "detalle": detalle or [],
    }


def _normalizar(texto) -> str:
    """Minusculas, sin tildes y con espacios colapsados (para comparar)."""
    s = unicodedata.normalize("NFKD", str(texto))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def _titulo(texto: str) -> str:
    return " ".join(texto.split()).title()


def _verificar_columnas(columnas, esperadas, archivo):
    faltan = [c for c in esperadas if c not in columnas]
    if faltan:
        raise EsquemaError(
            f"Al archivo '{archivo}' le falta(n) la(s) columna(s): "
            + ", ".join(f"'{c}'" for c in faltan)
        )


# ------------------------------------------------------------------- carga
def cargar(raw_dir: Path):
    """Lee los 7 archivos y verifica el esquema. Devuelve (datos, entrada)."""
    raw_dir = Path(raw_dir)
    datos = {}
    for archivo, columnas in ESQUEMA.items():
        ruta = raw_dir / archivo
        if not ruta.exists():
            raise EsquemaError(f"Falta el archivo '{archivo}' en '{raw_dir}'")
        try:
            df = pd.read_csv(ruta, encoding="utf-8-sig", dtype={"codigo_predial": "string"})
        except UnicodeDecodeError as e:
            raise EsquemaError(f"El archivo '{archivo}' no está codificado en UTF-8: {e}") from e
        _verificar_columnas(df.columns, columnas, archivo)
        datos[archivo] = df
    ruta = raw_dir / ARCHIVO_GEOJSON
    if not ruta.exists():
        raise EsquemaError(f"Falta el archivo '{ARCHIVO_GEOJSON}' en '{raw_dir}'")
    try:
        zonas = gpd.read_file(ruta, encoding="utf-8")
    except UnicodeDecodeError as e:
        raise EsquemaError(f"El archivo '{ARCHIVO_GEOJSON}' no está codificado en UTF-8: {e}") from e
    _verificar_columnas(zonas.columns, ESQUEMA_GEOJSON, ARCHIVO_GEOJSON)
    datos[ARCHIVO_GEOJSON] = zonas
    filas = {a: len(df) for a, df in datos.items()}
    ent = _entrada(
        "Filas leídas por archivo", sum(filas.values()), [],
        "Lectura en UTF-8 y comparación de columnas con el esquema esperado.",
        [f"{a}: {n} filas" for a, n in filas.items()],
    )
    ent["filas"] = filas
    return datos, ent


# -------------------------------------------------------------- duplicados
def quitar_duplicados(inm: pd.DataFrame):
    """Quita solo las filas exactamente iguales (todas las columnas)."""
    dup = inm.duplicated(keep="first")
    ids = sorted(inm.loc[dup, "id_inmueble"].dropna().unique())
    out = inm.loc[~dup].reset_index(drop=True)
    return out, _entrada(
        "Inmuebles duplicados", dup.sum(), ids,
        "Se conserva la primera fila de cada fila exactamente repetida.",
        [f"Filas antes: {len(inm)}; filas después: {len(out)}"],
    )


def marcar_conflictos_id(inm: pd.DataFrame):
    """Ids repetidos con contenido distinto: se conservan y se marcan."""
    out = inm.copy()
    conflicto = out["id_inmueble"].duplicated(keep=False) & out["id_inmueble"].notna()
    out["id_conflicto"] = conflicto
    ids = sorted(out.loc[conflicto, "id_inmueble"].unique())
    return out, _entrada(
        "Ids repetidos con contenido distinto", len(ids), ids,
        "No se eliminan filas; se marca id_conflicto para revisión manual.",
    )


# -------------------------------------------------------------- coordenadas
def corregir_coordenadas(inm: pd.DataFrame):
    out = inm.copy()
    lat, lon = out["latitud"], out["longitud"]
    faltan = lat.isna() | lon.isna()
    fuera_lat = ~lat.between(LAT_MIN, LAT_MAX) & ~faltan
    swap = fuera_lat & lon.between(LAT_MIN, LAT_MAX)
    out["coordenadas_corregidas"] = swap
    out.loc[swap, ["latitud", "longitud"]] = out.loc[swap, ["longitud", "latitud"]].values
    sin_arreglo = fuera_lat & ~swap
    ent = _entrada(
        "Coordenadas invertidas", swap.sum(), out.loc[swap, "id_inmueble"],
        f"Si la latitud queda fuera de {LAT_MIN}-{LAT_MAX} y la longitud cae en ese rango, "
        "se intercambian latitud y longitud y se marca coordenadas_corregidas.",
    )
    if sin_arreglo.any():
        ent["detalle"].append(
            "Fuera de rango sin corrección posible: "
            + ", ".join(out.loc[sin_arreglo, "id_inmueble"].astype(str))
        )
    ent["sin_coordenadas"] = [str(i) for i in out.loc[faltan, "id_inmueble"]]
    ent["detalle"].append(
        f"Filas sin latitud o longitud: {int(faltan.sum())}"
        + (" (" + ", ".join(ent["sin_coordenadas"]) + ")" if faltan.any() else "")
    )
    return out, ent


# ------------------------------------------------------------------ barrios
def barrios_canonicos(zonas: gpd.GeoDataFrame) -> dict:
    """Mapa {nombre normalizado: grafía canónica} desde la propiedad 'barrios'."""
    mapa = {}
    for cadena in zonas["barrios"].dropna():
        for b in str(cadena).split(","):
            b = " ".join(b.split())
            if b:
                mapa.setdefault(_normalizar(b), b)
    return mapa


def normalizar_barrios(df: pd.DataFrame, mapa: dict, col: str = "barrio", id_col: str = "id_inmueble"):
    out = df.copy()
    original = out[col].astype("string")
    nuevo, no_rec = [], []
    for v in original:
        if pd.isna(v):
            nuevo.append(v)
            no_rec.append(False)
            continue
        canon = mapa.get(_normalizar(v))
        if canon is None:
            nuevo.append(_titulo(v))
            no_rec.append(True)
        else:
            nuevo.append(canon)
            no_rec.append(False)
    out[col] = pd.array(nuevo, dtype="string")
    out["barrio_no_reconocido"] = no_rec
    cambio = (original != out[col]).fillna(False).to_numpy()
    mayus = original.fillna("").str.isupper().to_numpy()
    ent = _entrada(
        "Barrios normalizados", cambio.sum(), out.loc[cambio, id_col],
        "Se busca el barrio sin distinguir mayúsculas ni tildes en la lista canónica del GeoJSON "
        "y se usa su grafía canónica; si no aparece, formato título y bandera barrio_no_reconocido.",
        [
            f"Filas que venian en MAYÚSCULAS: {int(mayus.sum())}",
            f"Filas con barrio en mayúsculas después: {int(out[col].fillna('').str.isupper().sum())}",
            "Barrios no reconocidos: "
            + (", ".join(sorted(out.loc[out['barrio_no_reconocido'], col].unique())) or "ninguno"),
        ],
    )
    ent["mayusculas_antes"] = int(mayus.sum())
    ent["no_reconocidos"] = int(sum(no_rec))
    return out, ent


# --------------------------------------------------------------- imputacion
def moda_vulnerable(serie: pd.Series, orden: dict):
    """Moda de la serie; en empate gana el valor mas vulnerable."""
    s = serie.dropna()
    if s.empty:
        return None
    cuentas = s.value_counts()
    maximo = cuentas.max()
    candidatos = [v for v, c in cuentas.items() if c == maximo]
    return max(candidatos, key=lambda v: (orden.get(v, -1), str(v)))


def imputar(inm: pd.DataFrame):
    out = inm.copy()
    out["dato_imputado"] = False
    out["campos_imputados"] = ""
    celdas = {}
    sin_zona = []
    for col, orden in VULNERABILIDAD.items():
        global_mode = moda_vulnerable(out[col], orden)
        modas = {
            z: moda_vulnerable(g[col], orden) for z, g in out.groupby("id_zona")
        }
        vacio = out[col].isna()
        ids = []
        for idx in out.index[vacio]:
            zona = out.at[idx, "id_zona"]
            valor = None if pd.isna(zona) else modas.get(zona)
            if valor is None:
                valor = global_mode
                if pd.isna(zona):
                    sin_zona.append(out.at[idx, "id_inmueble"])
            out.at[idx, col] = valor
            out.at[idx, "dato_imputado"] = True
            previo = out.at[idx, "campos_imputados"]
            out.at[idx, "campos_imputados"] = f"{previo};{col}" if previo else col
            ids.append(out.at[idx, "id_inmueble"])
        celdas[col] = ids
    total = sum(len(v) for v in celdas.values())
    todos = sorted({i for v in celdas.values() for i in v})
    ent = _entrada(
        "Valores faltantes imputados", total, todos,
        "estado_estructural y material_predominante vacíos se llenan con la moda de su id_zona; "
        "en empate gana el valor mas vulnerable (orden de idea.md). Se marcan dato_imputado y "
        "campos_imputados. No se imputan los vacíos esperados (codigo_predial y avalúo de "
        "informales, distancias que no aplican, fecha_ultima_visita).",
        [f"{c}: {len(v)} celdas" for c, v in celdas.items()]
        + [f"Inmuebles con al menos un campo imputado: {len(todos)}"]
        + [
            "Sin id_zona (se usó la moda global): "
            + (", ".join(sorted(set(map(str, sin_zona)))) or "ninguno")
        ],
    )
    ent["sin_zona"] = sorted(set(map(str, sin_zona)))
    ent["celdas"] = {c: len(v) for c, v in celdas.items()}
    return out, ent


# ---------------------------------------------------------- construcción nueva
def marcar_construccion_nueva(inm: pd.DataFrame):
    out = inm.copy()
    out["construccion_nueva"] = out["anio_construccion_aprox"] == 2026
    out["sin_visita"] = out["fecha_ultima_visita"].isna()
    nueva_sin = out["construccion_nueva"] & out["sin_visita"]
    ent = _entrada(
        "Construcciones nuevas (2026)", out["construccion_nueva"].sum(),
        out.loc[out["construccion_nueva"], "id_inmueble"],
        "construccion_nueva si el año es 2026; sin_visita si fecha_ultima_visita esta vacia "
        "(en todos los inmuebles).",
        [
            f"Construcciones nuevas sin visita técnica: {int(nueva_sin.sum())}",
            f"Inmuebles sin visita (todos): {int(out['sin_visita'].sum())}",
        ],
    )
    ent["nuevas_sin_visita"] = int(nueva_sin.sum())
    return out, ent


# ------------------------------------------------------ validaciones cruzadas
def validar_personas(inm: pd.DataFrame, hog: pd.DataFrame):
    suma = hog.groupby("id_inmueble")["num_personas"].sum()
    cuenta = hog.groupby("id_inmueble").size()
    esp_p = inm["id_inmueble"].map(suma).fillna(0).astype(int)
    esp_h = inm["id_inmueble"].map(cuenta).fillna(0).astype(int)
    dif = (esp_p != inm["num_personas"]) | (esp_h != inm["num_hogares"])
    detalle = [
        f"{r.id_inmueble}: inmueble personas={r.num_personas} hogares={r.num_hogares}; "
        f"suma hogares.csv personas={p} hogares={h}"
        for r, p, h in zip(inm[dif].itertuples(), esp_p[dif], esp_h[dif])
    ]
    return _entrada(
        "Personas: inmueble vs suma de hogares", dif.sum(), inm.loc[dif, "id_inmueble"],
        "Solo se reporta; no se modifica ningún valor.", detalle,
    )


def hogares_huerfanos(inm: pd.DataFrame, hog: pd.DataFrame):
    huerfano = ~hog["id_inmueble"].isin(inm["id_inmueble"])
    return _entrada(
        "Hogares sin inmueble", huerfano.sum(), hog.loc[huerfano, "id_hogar"],
        "Solo se reporta; los hogares se conservan en su tabla.",
    )


def _niveles_compatibles(p, z) -> list:
    """Niveles compatibles con la posición del punto, con tolerancia de borde."""
    tol = TOLERANCIA_BORDE_M
    dentro_alta = z["alta"].covers(p)
    cerca_alta = p.distance(z["alta"].boundary) <= tol
    dentro_u = z["union"].covers(p)
    cerca_u = p.distance(z["union"].boundary) <= tol
    if dentro_alta:
        comp = {"alta", "media"} if cerca_alta else {"alta"}
    elif cerca_alta:
        comp = {"alta", "media"}
    elif dentro_u:
        comp = {"media", "baja"} if cerca_u else {"media"}
    elif cerca_u:
        comp = {"media", "baja"}
    else:
        comp = {"baja"}
    return sorted(comp)


def validar_geografia(inm: pd.DataFrame, zonas: gpd.GeoDataFrame):
    """Punto dentro del polígono de su zona y nivel_amenaza vs polígono.

    El nivel 'baja' se define fuera de los polígonos alta/media, por lo que un
    punto fuera de su zona con nivel 'baja' es lo esperado y no se reporta.
    """
    poli = zonas[zonas["elemento"] == "zona"]
    pts = gpd.GeoSeries(
        gpd.points_from_xy(inm["longitud"], inm["latitud"]), crs="EPSG:4326"
    ).to_crs(CRS_METROS)
    poli_m = poli.to_crs(CRS_METROS)
    por_zona = {}
    for z, g in poli_m.groupby("id_zona"):
        por_zona[z] = {
            "union": g.geometry.union_all(),
            "alta": g[g["nivel_amenaza"] == "alta"].geometry.union_all(),
        }
    zonas_inexistentes, fuera, niveles = [], [], []
    for i in range(len(inm)):
        r = inm.iloc[i]
        z = por_zona.get(r["id_zona"])
        if z is None:
            zonas_inexistentes.append(r["id_inmueble"])
            continue
        if pd.isna(r["latitud"]) or pd.isna(r["longitud"]):
            continue
        p = pts.iloc[i]
        dentro = p.distance(z["union"]) <= TOLERANCIA_BORDE_M
        compat = _niveles_compatibles(p, z)
        if not dentro and r["nivel_amenaza"] != "baja":
            fuera.append((r["id_inmueble"], r["id_zona"], r["nivel_amenaza"], p.distance(z["union"])))
        if r["nivel_amenaza"] not in compat:
            niveles.append((r["id_inmueble"], r["nivel_amenaza"], compat))
    e_fuera = _entrada(
        "Punto fuera del polígono de su zona", len(fuera), [f[0] for f in fuera],
        f"Solo se reporta (distancia en metros, EPSG:9377). Un punto a {TOLERANCIA_BORDE_M:g} m o menos del polígono se considera dentro (borde). Los puntos con nivel 'baja' "
        "quedan fuera de los polígonos por definición y no se cuentan.",
        [f"{i} ({z}, nivel {n}): {d:.1f} m al polígono" for i, z, n, d in fuera],
    )
    e_nivel = _entrada(
        "nivel_amenaza vs polígono", len(niveles), [n[0] for n in niveles],
        "Solo se reporta. Niveles compatibles: dentro del polígono alta -> alta; dentro de media -> media; "
        "fuera de ambos -> baja. Un punto a "
        f"{TOLERANCIA_BORDE_M:g} m o menos de un borde (EPSG:9377) es compatible con los dos niveles contiguos. "
        "Hay desajuste solo si el nivel declarado no está entre los compatibles.",
        [f"{i}: declarado {d}, compatibles según polígono: {{{', '.join(e)}}}" for i, d, e in niveles],
    )
    if zonas_inexistentes:
        e_fuera["detalle"].append("id_zona sin polígono: " + ", ".join(zonas_inexistentes))
    return e_fuera, e_nivel


# ------------------------------------------------------------ otras tablas
def procesar_eventos(ev: pd.DataFrame, mapa_barrios: dict, fecha_referencia: date | None = None):
    hoy = fecha_referencia or FECHA_REFERENCIA
    out = ev.copy()
    crudo = out["fecha"].copy()
    out["fecha"] = pd.to_datetime(out["fecha"], errors="coerce")
    malas = out["fecha"].isna()
    e_malas = _entrada(
        "Fechas de eventos no interpretables", malas.sum(), out.loc[malas, "id_evento"],
        "Se dejan vacías y se reportan.",
        [f"{i}: valor original '{v}'" for i, v in zip(out.loc[malas, "id_evento"], crudo[malas])],
    )
    out["fecha_futura"] = out["fecha"] > pd.Timestamp(hoy)
    out, ent_b = normalizar_barrios(out, mapa_barrios, "barrio", "id_evento")
    fut = out["fecha_futura"]
    ent = _entrada(
        "Evento con fecha futura", fut.sum(), out.loc[fut, "id_evento"],
        f"Fecha posterior a la fecha de referencia ({hoy.isoformat()}); se marca fecha_futura y se conserva la fila.",
        [f"{r.id_evento}: {r.fecha.date()}" for r in out[fut].itertuples()],
    )
    return out, ent, ent_b, e_malas


def expandir_estaciones(est: pd.DataFrame):
    filas = []
    for r in est.itertuples():
        for z in str(r.zonas_cubiertas).split(","):
            z = z.strip()
            if z:
                filas.append({"id_estacion": r.id_estacion, "nombre": r.nombre, "id_zona": z})
    out = pd.DataFrame(filas, columns=["id_estacion", "nombre", "id_zona"])
    return out, _entrada(
        "Estaciones: zonas cubiertas", len(out), est["id_estacion"],
        "zonas_cubiertas pasa a una tabla larga (una fila por estacion y zona).",
    )


def procesar_lluvia(ll: pd.DataFrame):
    out = ll.copy()
    crudo = out["fecha_hora"].copy()
    out["fecha_hora"] = pd.to_datetime(out["fecha_hora"], errors="coerce")
    malas = out["fecha_hora"].isna()
    ids = [f"{e} | {v}" for e, v in zip(out.loc[malas, "id_estacion"], crudo[malas])]
    return out, _entrada(
        "Lluvia horaria: fechas no interpretables", malas.sum(), ids,
        "fecha_hora se convierte a fecha y hora; las no válidas quedan vacías y se reportan "
        "(estación | valor original).",
    )


def marcar_prioridad(inm: pd.DataFrame):
    out = inm.copy()
    out["visita_tecnica_prioritaria"] = out["dato_imputado"] | (
        out["construccion_nueva"] & out["sin_visita"]
    )
    return out, _entrada(
        "Visita técnica prioritaria", out["visita_tecnica_prioritaria"].sum(),
        out.loc[out["visita_tecnica_prioritaria"], "id_inmueble"],
        "Inmueble con dato imputado o construcción nueva sin visita.",
    )


# ------------------------------------------------------------------ reporte
def _lista(ids, maximo=60):
    if not ids:
        return "ninguno"
    txt = ", ".join(ids[:maximo])
    return txt + (f" ... (+{len(ids) - maximo} más)" if len(ids) > maximo else "")


def generar_reporte(entradas: dict, filas_salida: dict, hoy: date) -> str:
    L = ["# Reporte de limpieza de datos", "",
         f"Generado con datos sintéticos del reto (fecha de referencia: {hoy.isoformat()}). "
         "Solo contiene conteos e identificadores sintéticos; no incluye datos de hogares.", ""]
    L += ["## 1. Filas por archivo", "", "| Archivo | Filas leídas | Filas limpias |", "|---|---|---|"]
    for a, n in entradas["carga"]["filas"].items():
        L.append(f"| {a} | {n} | {filas_salida.get(a, n)} |")
    L.append("")

    def seccion(titulo, e):
        L.append(f"### {titulo}")
        L.append("")
        L.append(f"- Cantidad: {e['cantidad']}")
        if e["ids"]:
            L.append(f"- Ids: {_lista(e['ids'])}")
        L.append(f"- Tratamiento: {e['tratamiento']}")
        for d in e["detalle"]:
            L.append(f"- {d}")
        L.append("")

    L += ["## 2. Errores corregidos", ""]
    seccion("2.1 Duplicados (FR-002)", entradas["duplicados"])
    seccion("2.1b Ids repetidos con contenido distinto", entradas["conflictos"])
    seccion("2.2 Coordenadas invertidas (FR-003)", entradas["coordenadas"])
    seccion("2.3 Barrios normalizados (FR-004)", entradas["barrios"])
    seccion("2.4 Valores imputados (FR-005)", entradas["imputacion"])
    seccion("2.5 Construcciones nuevas (FR-006)", entradas["nuevas"])
    seccion("2.6 Visita técnica prioritaria", entradas["prioridad"])
    L += ["## 3. Validaciones cruzadas (FR-007)", ""]
    seccion("3.1 Personas del inmueble vs hogares", entradas["personas"])
    seccion("3.2 Punto fuera del polígono de su zona", entradas["fuera"])
    seccion("3.3 nivel_amenaza vs polígono", entradas["nivel"])
    seccion("3.4 Hogares sin inmueble", entradas["huerfanos"])
    L += ["## 4. Evento con fecha futura", ""]
    seccion("Eventos históricos", entradas["futuro"])
    seccion("Barrios de eventos normalizados", entradas["barrios_eventos"])
    seccion("Fechas de eventos no interpretables", entradas["fechas_eventos"])
    L += ["## 5. Otras tablas", ""]
    seccion("Estaciones", entradas["estaciones"])
    seccion("Lluvia horaria", entradas["lluvia"])
    return "\n".join(L).rstrip() + "\n"


# --------------------------------------------------------------------- main
def main(raw_dir=None, out_dir=None, docs_dir=RAIZ / "docs", fecha_referencia: date | None = None):
    """docs_dir=None omite la copia del reporte a docs/."""
    hoy = fecha_referencia or FECHA_REFERENCIA
    raw_dir = Path(raw_dir) if raw_dir is not None else RAIZ / "data" / "raw"
    out_dir = Path(out_dir) if out_dir is not None else RAIZ / "data" / "processed"
    datos, e_carga = cargar(raw_dir)
    zonas = datos[ARCHIVO_GEOJSON]
    inm, hog = datos["inmuebles.csv"], datos["hogares.csv"]

    inm, e_dup = quitar_duplicados(inm)
    inm, e_conf = marcar_conflictos_id(inm)
    inm, e_coord = corregir_coordenadas(inm)
    mapa = barrios_canonicos(zonas)
    inm, e_bar = normalizar_barrios(inm, mapa)
    inm, e_imp = imputar(inm)
    inm, e_nue = marcar_construccion_nueva(inm)
    inm, e_pri = marcar_prioridad(inm)
    e_per = validar_personas(inm, hog)
    e_hue = hogares_huerfanos(inm, hog)
    e_fuera, e_nivel = validar_geografia(inm, zonas)
    ev, e_fut, e_bev, e_fev = procesar_eventos(datos["eventos_historicos.csv"], mapa, hoy)
    est, e_est = expandir_estaciones(datos["estaciones_lluvia.csv"])
    ll, e_ll = procesar_lluvia(datos["lluvia_horaria_sep2026.csv"])

    out_dir.mkdir(parents=True, exist_ok=True)
    for col in ("avaluo_catastral_cop", "distancia_cauce_m", "distancia_vegetacion_m"):
        inm[col] = inm[col].round().astype("Int64")
    kw = {"index": False, "encoding": "utf-8", "lineterminator": "\n"}
    inm.to_csv(out_dir / "inmuebles_limpios.csv", **kw)
    hog.to_csv(out_dir / "hogares_limpios.csv", **kw)
    ev.to_csv(out_dir / "eventos_limpios.csv", date_format="%Y-%m-%d", **kw)
    est.to_csv(out_dir / "estaciones_zonas.csv", **kw)
    ll.to_csv(out_dir / "lluvia_horaria.csv", date_format="%Y-%m-%d %H:%M", **kw)
    shutil.copyfile(raw_dir / ARCHIVO_GEOJSON, out_dir / "zonas_amenaza.geojson")

    filas_salida = {
        "inmuebles.csv": len(inm), "hogares.csv": len(hog),
        "eventos_historicos.csv": len(ev), "estaciones_lluvia.csv": len(est),
        "lluvia_horaria_sep2026.csv": len(ll),
    }
    reporte = generar_reporte(
        {
            "carga": e_carga, "duplicados": e_dup, "coordenadas": e_coord,
            "barrios": e_bar, "imputacion": e_imp, "nuevas": e_nue,
            "prioridad": e_pri, "conflictos": e_conf, "fechas_eventos": e_fev, "personas": e_per, "fuera": e_fuera,
            "nivel": e_nivel, "huerfanos": e_hue, "futuro": e_fut,
            "barrios_eventos": e_bev, "estaciones": e_est, "lluvia": e_ll,
        },
        filas_salida, hoy,
    )
    destinos = [out_dir / "reporte_limpieza.md"]
    if docs_dir is not None:
        destinos.append(Path(docs_dir) / "reporte_limpieza.md")
    for destino in destinos:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "w", encoding="utf-8", newline="\n") as f:
            f.write(reporte)
    return {
        "inmuebles": inm, "hogares": hog, "eventos": ev, "estaciones": est,
        "lluvia": ll, "reporte": reporte, "e_conflictos": e_conf, "e_fechas_eventos": e_fev, "e_lluvia": e_ll,
        "entradas": {"duplicados": e_dup, "coordenadas": e_coord, "barrios": e_bar,
                     "imputacion": e_imp, "nuevas": e_nue, "futuro": e_fut},
    }


def _cli():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Limpieza de datos del reto de prevención del riesgo")
    ap.add_argument("--raw", default=str(RAIZ / "data" / "raw"))
    ap.add_argument("--out", default=str(RAIZ / "data" / "processed"))
    ap.add_argument("--docs", default=str(RAIZ / "docs"),
                    help="carpeta donde también se copia el reporte")
    ap.add_argument("--sin-docs", action="store_true", help="no copiar el reporte a docs/")
    ap.add_argument("--fecha-referencia", default=FECHA_REFERENCIA.isoformat(),
                    help="AAAA-MM-DD (por defecto %(default)s)")
    args = ap.parse_args()
    try:
        fecha = date.fromisoformat(args.fecha_referencia)
    except ValueError:
        raise SystemExit(f"Fecha de referencia inválida: '{args.fecha_referencia}' (use AAAA-MM-DD)")
    t0 = time.time()
    try:
        res = main(args.raw, args.out, None if args.sin_docs else args.docs, fecha)
    except EsquemaError as e:
        raise SystemExit(f"Error de esquema: {e}")
    en = res["entradas"]
    print(f"Inmuebles limpios: {len(res['inmuebles'])}")
    print(f"Duplicados quitados: {en['duplicados']['cantidad']}")
    print(f"Coordenadas corregidas: {en['coordenadas']['cantidad']}")
    print(f"Barrios normalizados: {en['barrios']['cantidad']}")
    print(f"Celdas imputadas: {en['imputacion']['cantidad']}")
    print(f"Construcciones nuevas: {en['nuevas']['cantidad']} "
          f"(sin visita: {en['nuevas']['nuevas_sin_visita']})")
    print(f"Listo en {time.time() - t0:.1f} s. Salidas en {args.out}")


if __name__ == "__main__":
    _cli()
