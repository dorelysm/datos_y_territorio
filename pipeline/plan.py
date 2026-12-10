"""Plan de prevención F2: medida por inmueble, efectos, prioridad por zona, meta de reducción y costeo.

Reglas, fórmulas y supuestos: docs/plan.md. Funciones puras (sin base de datos) más `calcular_plan(db, settings)`
y `calcular_desde_datos` (CSV / DataFrames, para pruebas) y `guardar_plan(db, resultado)`.
Los datos de hogares se usan solo en memoria (personas vulnerables por inmueble) y las salidas son agregados.
"""
from __future__ import annotations

import csv
import json
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import Session

from pipeline import modelo

logger = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parents[1]
DIR_PROCESADOS = RAIZ / "data" / "processed"
# Las salidas van a data/salidas, no a data/processed: esa carpeta es la entrada de api.carga (y de las
# pruebas), y unos resultados ahí se cargarían como si fueran datos.
DIR_SALIDAS = RAIZ / "data" / "salidas"
COSTOS_CSV = RAIZ / "data" / "raw" / "costos_referencia.csv"

# ---- Constantes del método --------------------------------------------------------------
REUBICAR = "Reubicar"
MITIGAR = "Mitigar"
VIGILAR = "Vigilar y controlar la ocupación"
COMUNICAR = "Comunicar a las familias"
ORDEN_MEDIDA = {REUBICAR: 0, MITIGAR: 1, VIGILAR: 2, COMUNICAR: 3}

REGLAS = {
    "R1": (REUBICAR, "Crítico, en amenaza alta, no mitigable (pendiente > 45 % o a menos de 30 m del cauce) y con "
           "estado malo o material precario: se propone reubicar, pendiente de concepto técnico de la entidad."),
    "R2": (MITIGAR, "Crítico o alto en una zona con concentración (al menos 5 inmuebles críticos o altos, o el 20 % "
           "de la zona): obra colectiva según la amenaza y mejoramiento de la vivienda si está en mal estado."),
    "R2b": (MITIGAR, "Crítico o alto fuera de una zona con concentración y sin motivo de vigilancia: mejoramiento "
            "estructural individual."),
    "R3": (VIGILAR, "Construcción nueva de 2026, sin visita técnica o con datos imputados: se programa la visita "
           "técnica y se controla la ocupación."),
    "R4": (COMUNICAR, "Inmueble medio o bajo: alertas y ficha informativa para la familia."),
}
SEGUIMIENTO_R1 = "pendiente de concepto técnico"
SEGUIMIENTO_INICIAL = "identificado"

R1_PENDIENTE_PCT = 45.0
R1_DISTANCIA_CAUCE_M = 30.0
R2_MIN_INMUEBLES = 5
R2_MIN_FRACCION = 0.20
FACTOR_OBRA = {"deslizamiento": 0.6, "inundacion": 0.6, "incendio_forestal": 0.5}
FACTOR_OBRA_SENSIBILIDAD = {"deslizamiento": 0.8, "inundacion": 0.8, "incendio_forestal": 0.7}
PESO_EVENTOS_PRIORIDAD = 10.0
FRACCION_FRENTE_LADERA = 0.5      # frente de ladera = perímetro de la zona × 0,5
FRACCION_FALLBACK_CAUCE = 0.5     # sin cauce mapeado: perímetro de la zona × 0,5
FRACCION_CORTAFUEGO = 0.10        # franja cortafuego = 10 % del área de la zona
ANIOS_LIMPIEZA = 1
PRECARIOS = ("bahareque", "madera", "recuperad")

SUPUESTOS = [
    "Cada inmueble recibe una sola medida: la primera regla que cumple (R1, R2, R3, R4).",
    "La obra colectiva de una zona afecta a todos sus inmuebles (amenaza × 0,6; franja cortafuego × 0,5), "
    "también a los que quedaron en R3 o R4; el costo de la obra se asigna al grupo Mitigar de la zona.",
    "Reubicar lleva la exposición a 0; el mejoramiento lleva estado a bueno y material a concreto.",
    "El puntaje se recalcula con los mismos pesos y umbrales de nivel de la corrida del modelo.",
    "Frente de ladera = perímetro de la zona × 0,5 (muro y drenaje); longitud de cauce = tramo de los cauces de la "
    "zona dentro de ella; si no hay, el de cualquier cauce que cruce la zona; si tampoco, perímetro × 0,5 (con "
    "canalización y 1 año de limpieza); franja cortafuego = 10 % del área de la zona.",
    "La obra solo se aplica (efecto y costo) en zonas que califican y tienen al menos un inmueble en R2.",
    "Los factores de obra (× 0,6 y × 0,5) son supuestos, no eficacia medida: la meta de reducción de críticos "
    "depende de ellos (ver sensibilidad_obra).",
    "Inmuebles sin id_zona se excluyen del plan y de sus totales (se informa cuántos).",
    "Los costos unitarios salen de costos_referencia.csv, son de referencia y no incluyen suelo, diseño ni inflación.",
    "Personas vulnerables = menores de 5, adultos mayores y personas con discapacidad (suma, sin pasar de las "
    "personas del hogar); personas protegidas = las de inmuebles que dejan de ser críticos o altos.",
    "Reubicar es una propuesta: la declaratoria de riesgo no mitigable la hace la entidad competente.",
]


# ---- Reglas por inmueble ------------------------------------------------------------------
def _precario(material) -> bool:
    n = modelo.normalizar(material)
    return any(k in n for k in PRECARIOS)


def _mal_estado(estado) -> bool:
    return "malo" in modelo.normalizar(estado)


def _num(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return math.nan
    return x


def no_mitigable(f) -> bool:
    """Pendiente > 45 % o a menos de 30 m del cauce (dato faltante = no cumple)."""
    pend, dist = _num(f.get("pendiente_terreno_pct")), _num(f.get("distancia_cauce_m"))
    return (not math.isnan(pend) and pend > R1_PENDIENTE_PCT) or (not math.isnan(dist) and dist < R1_DISTANCIA_CAUCE_M)


def requiere_vigilancia(f) -> bool:
    return any(bool(f.get(k)) and not pd.isna(f.get(k)) for k in ("construccion_nueva", "sin_visita", "dato_imputado"))


def asignar_medida(f, zona_califica: bool) -> str:
    """Id de regla (R1, R2, R2b, R3 o R4) de un inmueble; `f` mapea nombres de campo a valores.
    `zona_califica`: su zona concentra inmuebles críticos o altos y admite obra colectiva."""
    nivel = f["nivel"]
    cr_al = nivel in ("crítico", "alto")
    if (nivel == "crítico" and modelo.normalizar(f.get("nivel_amenaza")) == "alta" and no_mitigable(f)
            and (_mal_estado(f.get("estado_estructural")) or _precario(f.get("material_predominante")))):
        return "R1"
    if cr_al and zona_califica:
        return "R2"
    if requiere_vigilancia(f):
        return "R3"
    return "R2b" if cr_al else "R4"


def necesita_mejoramiento(f) -> bool:
    n = modelo.normalizar(f.get("estado_estructural"))
    return n in ("regular", "malo") or _precario(f.get("material_predominante"))


def zonas_que_califican(pl: pd.DataFrame) -> pd.Series:
    """True por id_zona: ≥ 5 inmuebles críticos o altos, o ≥ 20 % de la zona, y amenaza con obra posible."""
    ca = pl["nivel"].isin(["crítico", "alto"])
    n_ca = ca.groupby(pl["id_zona"]).sum()
    n = pl.groupby("id_zona").size()
    fam = pl.groupby("id_zona")["fam"].first()
    ok = ((n_ca >= R2_MIN_INMUEBLES) | (n_ca / n >= R2_MIN_FRACCION)) & (n_ca > 0) & fam.isin(list(FACTOR_OBRA))
    return ok.rename("califica")


# ---- Efectos y meta -----------------------------------------------------------------------
def aplicar_efectos(pl: pd.DataFrame, regla: pd.Series, califica: pd.Series, w1: float, w2: float,
                    umbrales: dict, factores: dict | None = None) -> pd.DataFrame:
    """Recalcula puntaje y nivel con los efectos de las medidas. `pl`: columnas del modelo (amenaza, vf,
    t_est, t_mat, vs, exposicion, puntaje, nivel, id_zona, fam, estado_estructural, material_predominante).
    `califica`: zonas donde se ejecuta la obra (la misma condición que genera su costo); `factores`: factor de obra por
    familia (por defecto FACTOR_OBRA). Sin efecto sobre un inmueble: conserva su puntaje y nivel originales."""
    factores = factores or FACTOR_OBRA
    w_est, w_mat = modelo.W_FISICA["est"], modelo.W_FISICA["mat"]
    fam_zona = pl.groupby("id_zona")["fam"].first()
    factor = pl["id_zona"].map(lambda z: factores.get(fam_zona.get(z), 1.0) if bool(califica.get(z, False)) else 1.0)
    reubica = regla == "R1"
    mejora = regla.isin(["R2", "R2b"]) & pl.apply(necesita_mejoramiento, axis=1)
    vf = pl["vf"] - mejora * (w_est * pl["t_est"] + w_mat * pl["t_mat"])
    e = pl["exposicion"].where(~reubica, 0.0)
    nuevo = modelo.puntaje(pl["amenaza"] * factor, vf, pl["vs"], e, w1, w2)
    cambia = reubica | mejora | (factor < 1.0)
    out = pd.DataFrame(index=pl.index)
    out["puntaje_despues"] = nuevo.where(cambia, pl["puntaje"])
    out["nivel_despues"] = [n if c else modelo.nivel(p, umbrales)
                            for n, c, p in zip(pl["nivel"], ~cambia, out["puntaje_despues"])]
    out["mejora"], out["reubica"], out["factor_obra"] = mejora, reubica, factor
    return out


VERSION_RESUMEN = 2  # 2: justificación y población por zona


def componentes_prioridad(pl: pd.DataFrame) -> pd.DataFrame:
    """Componentes de la prioridad por zona (índice id_zona): `riesgo_ponderado` = Σ(puntaje × (1 + vulnerables/personas))
    de los inmuebles críticos y altos; `eventos`; `aporte_eventos` = 10 × eventos normalizados (0..1); `prioridad` (suma)."""
    ca = pl[pl["nivel"].isin(["crítico", "alto"])]
    pers = ca["num_personas"].fillna(0)
    peso = 1.0 + np.divide(ca["vulnerables"].fillna(0), pers, out=np.zeros(len(ca)), where=pers.to_numpy() > 0)
    base = (ca["puntaje"] * peso).groupby(ca["id_zona"]).sum().reindex(pl["id_zona"].unique()).fillna(0.0)
    ev = pl.groupby("id_zona")["n_eventos_zona"].first().reindex(base.index).fillna(0.0)
    norm = ev / ev.max() if ev.max() > 0 else ev * 0.0
    out = pd.DataFrame({"riesgo_ponderado": base, "eventos": ev, "aporte_eventos": PESO_EVENTOS_PRIORIDAD * norm})
    out["prioridad"] = out["riesgo_ponderado"] + out["aporte_eventos"]
    return out


def prioridad_zona(pl: pd.DataFrame) -> pd.Series:
    """Σ(puntaje × (1 + vulnerables/personas)) de los inmuebles críticos y altos + 10 × eventos normalizados (0..1)."""
    return componentes_prioridad(pl)["prioridad"].rename("prioridad")


# ---- Costos y geometría ----------------------------------------------------------------------
CLAVES_COSTO = (("reubic", "reubicacion"), ("mejoramiento", "mejoramiento"), ("muro", "muro"),
                ("drenaje", "drenaje"), ("canaliz", "canalizacion"), ("limpieza", "limpieza_cauce"),
                ("cortafuego", "cortafuego"), ("visita", "visita"))


def costos_desde_filas(filas) -> dict[str, dict]:
    """{clave: {"nombre", "unidad", "cop"}} desde pares (intervención, unidad, costo)."""
    out: dict[str, dict] = {}
    for nombre, unidad, cop in filas:
        n = modelo.normalizar(nombre)
        for frag, clave in CLAVES_COSTO:
            if frag in n and clave not in out and cop is not None:
                out[clave] = {"nombre": nombre, "unidad": unidad, "cop": float(cop)}
    return out


def costos_desde_csv(ruta: Path = COSTOS_CSV) -> dict[str, dict]:
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        return costos_desde_filas((r["intervencion"].strip(), r["unidad"].strip(), float(r["costo_referencia_cop"]))
                                  for r in csv.DictReader(f))


def medidas_zonas(zonas: dict, cauces: list) -> dict[str, dict]:
    """Perímetro (m), área (ha) y longitud de cauce (m) por zona. `zonas`: {id_zona: geometría WGS84 (unión de sus
    polígonos)}; `cauces`: [(id_zona, línea WGS84)]. Se proyecta de forma local (equirrectangular)."""
    from shapely.ops import transform, unary_union
    out = {}
    for z, g in zonas.items():
        lat0 = math.radians(g.centroid.y)
        proy = lambda x, y, zz=None, c=math.cos(lat0): (x * 111320.0 * c, y * 110574.0)  # noqa: E731
        gp = transform(proy, g)
        propios = [transform(proy, c) for iz, c in cauces if iz == z]
        todos = [transform(proy, c) for _, c in cauces]
        largo = sum(c.intersection(gp).length for c in propios)
        if largo <= 0:
            largo = sum(c.intersection(gp).length for c in todos)
        out[z] = {"perimetro_m": float(gp.boundary.length), "area_ha": float(gp.area / 10_000.0),
                  "cauce_m": float(largo) if largo > 0 else None}
    return out


def costo_obra(fam: str, geo: dict | None, costos: dict) -> dict:
    """Costo de la obra colectiva de una zona y sus cantidades (supuestos en docs/plan.md)."""
    if not geo or fam not in FACTOR_OBRA:
        return {"obra": None, "costo": 0.0, "cantidad": None, "unidad": None, "detalle": {}}
    if fam == "deslizamiento":
        m = geo["perimetro_m"] * FRACCION_FRENTE_LADERA
        det = {"muro_ladera": m * costos["muro"]["cop"], "drenaje_ladera": m * costos["drenaje"]["cop"]}
        return {"obra": "muro de contención y drenaje en ladera", "costo": sum(det.values()), "cantidad": m,
                "unidad": "m de frente de ladera", "detalle": det}
    if fam == "inundacion":
        m = geo["cauce_m"] or geo["perimetro_m"] * FRACCION_FALLBACK_CAUCE
        det = {"canalizacion": m * costos["canalizacion"]["cop"],
               "limpieza_cauce": m * ANIOS_LIMPIEZA * costos["limpieza_cauce"]["cop"]}
        return {"obra": "canalización y limpieza de cauce", "costo": sum(det.values()), "cantidad": m,
                "unidad": "m de cauce", "detalle": det}
    ha = geo["area_ha"] * FRACCION_CORTAFUEGO
    det = {"franja_cortafuego": ha * costos["cortafuego"]["cop"]}
    return {"obra": "franja cortafuego", "costo": sum(det.values()), "cantidad": ha, "unidad": "ha", "detalle": det}


# ---- Núcleo puro ------------------------------------------------------------------------------
def _pct(a: int, d: int):
    return round(100.0 * (a - d) / a, 1) if a else None


def calcular_desde_datos(df: pd.DataFrame, inm: pd.DataFrame, hog: pd.DataFrame, geos: dict, costos: dict,
                         tipos_zona: dict | None = None) -> pd.DataFrame:
    """Plan a partir del resultado del modelo `df` (con `df.attrs['meta']`), los inmuebles `inm` (indexados por
    id_inmueble), los hogares `hog` ya descifrados, la geometría por zona `geos` (ver `medidas_zonas`) y los costos.
    Devuelve las filas del plan (columnas de plan_prevencion + detalle); `attrs['resumen']` lleva los agregados
    y `attrs['inmuebles']` la medida y niveles por inmueble (sin datos de hogares)."""
    t0 = time.perf_counter()
    meta = df.attrs["meta"]
    w1, w2, umbrales = meta["w1_usado"], meta["w2_usado"], meta["umbrales_nivel"]
    pl = df.set_index("id_inmueble").copy()
    sin_zona = int(pl["id_zona"].isna().sum())
    pl = pl[pl["id_zona"].notna()].copy()
    for c in ("pendiente_terreno_pct", "distancia_cauce_m", "construccion_nueva", "sin_visita", "dato_imputado"):
        pl[c] = inm[c].reindex(pl.index) if c in inm else np.nan
    if len(hog):
        h = hog.copy()
        v = h[["menores_5", "adultos_mayores", "personas_discapacidad"]].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1)
        h["vul"] = np.minimum(v, pd.to_numeric(h["num_personas"], errors="coerce").fillna(v))
        pl["vulnerables"] = h.groupby("id_inmueble")["vul"].sum().reindex(pl.index).fillna(0.0)
        cats = h[["menores_5", "adultos_mayores", "personas_discapacidad"]].apply(pd.to_numeric, errors="coerce").fillna(0)
        cats["id_inmueble"] = h["id_inmueble"]
        for k, ag in cats.groupby("id_inmueble")[["menores_5", "adultos_mayores", "personas_discapacidad"]].sum().items():
            pl[k] = ag.reindex(pl.index).fillna(0.0)
    else:
        pl["vulnerables"] = 0.0
        for k in ("menores_5", "adultos_mayores", "personas_discapacidad"):
            pl[k] = 0.0
    pl["num_personas"] = pl["num_personas"].fillna(0)

    califica = zonas_que_califican(pl)
    registros = pl.to_dict("index")
    regla = pd.Series({i: asignar_medida(f, bool(califica.get(f["id_zona"], False))) for i, f in registros.items()})
    medida = regla.map(lambda r: REGLAS[r][0])
    con_obra = (regla == "R2").groupby(pl["id_zona"]).any()  # la obra se hace (y se cobra) solo si hay R2
    ef = aplicar_efectos(pl, regla, con_obra, w1, w2, umbrales)
    ef_sens = aplicar_efectos(pl, regla, con_obra, w1, w2, umbrales, FACTOR_OBRA_SENSIBILIDAD)
    pl = pl.join(ef)
    pl["regla"], pl["medida"] = regla, medida
    pl["critico_antes"] = pl["nivel"] == "crítico"
    pl["critico_despues"] = pl["nivel_despues"] == "crítico"
    orden_nivel = {"bajo": 0, "medio": 1, "alto": 2, "crítico": 3}
    pl["baja_nivel"] = pl["nivel_despues"].map(orden_nivel) < pl["nivel"].map(orden_nivel)
    pl["protegido"] = pl["nivel"].isin(["crítico", "alto"]) & ~pl["nivel_despues"].isin(["crítico", "alto"])
    pl["pers_prot"] = pl["num_personas"].where(pl["protegido"], 0)
    pl["vul_prot"] = pl["vulnerables"].where(pl["protegido"], 0)

    comp = componentes_prioridad(pl)
    prior = comp["prioridad"]
    orden_zonas = prior.sort_values(ascending=False, kind="stable").index.tolist()
    rango = {z: i + 1 for i, z in enumerate(orden_zonas)}

    # Costos por zona
    fam_zona = pl.groupby("id_zona")["fam"].first()
    c = {k: costos[k]["cop"] for k in costos}
    obra = {}
    for z in orden_zonas:
        obra[z] = costo_obra(fam_zona.get(z), geos.get(z), costos) if bool(con_obra.get(z, False)) else \
            {"obra": None, "costo": 0.0, "cantidad": None, "unidad": None, "detalle": {}}
    filas = []
    for z in orden_zonas:
        sub = pl[pl["id_zona"] == z]
        for med in sorted(sub["medida"].unique(), key=ORDEN_MEDIDA.get):
            g = sub[sub["medida"] == med]
            n_mej = int(g["mejora"].sum())
            costo_reub = c["reubicacion"] * len(g) if med == REUBICAR else 0.0
            costo_mej = c["mejoramiento"] * n_mej
            costo_obra_g = obra[z]["costo"] if med == MITIGAR else 0.0
            costo_vis = c["visita"] * len(g) if med == VIGILAR else 0.0
            reglas = g["regla"].value_counts()
            texto = "; ".join(f"{r}: {REGLAS[r][1]} ({int(reglas[r])})" for r in sorted(reglas.index))
            filas.append({
                "id_zona": z, "medida": med, "regla": texto, "reglas_ids": ",".join(sorted(reglas.index)),
                "inmuebles": len(g), "personas": int(g["num_personas"].sum()),
                "personas_vulnerables": int(round(g["vulnerables"].sum())),
                "criticos_antes": int(g["critico_antes"].sum()), "criticos_despues": int(g["critico_despues"].sum()),
                "costo_estimado": int(round(costo_reub + costo_mej + costo_obra_g + costo_vis)),
                "costo_reubicacion": int(round(costo_reub)), "costo_mejoramiento": int(round(costo_mej)),
                "costo_obra": int(round(costo_obra_g)), "costo_visitas": int(round(costo_vis)),
                "inmuebles_mejoramiento": n_mej, "bajan_de_nivel": int(g["baja_nivel"].sum()),
                "personas_protegidas": int(g["pers_prot"].sum()),
                "vulnerables_protegidos": int(round(g["vul_prot"].sum())),
                "prioridad_zona": round(float(prior[z]), 2)})
    plan = pd.DataFrame(filas)
    plan.insert(0, "orden", range(1, len(plan) + 1))
    plan.attrs["inmuebles"] = pl.reset_index()[["id_inmueble", "id_zona", "regla", "medida", "nivel", "nivel_despues",
                                                "puntaje", "puntaje_despues"]]
    plan.attrs["resumen"] = _resumen(plan, pl, prior, rango, obra, fam_zona, califica, meta, costos,
                                     time.perf_counter() - t0, comp)
    res = plan.attrs["resumen"]
    ca0 = pl["nivel"].isin(["crítico", "alto"])
    prot_s = ca0 & ~ef_sens["nivel_despues"].isin(["crítico", "alto"])
    res["sensibilidad_obra"] = {
        "nota": "Con factores de obra menos optimistas. La meta del plan base depende de los factores supuestos "
                "(x 0,6; cortafuego x 0,5), no de una eficacia medida.",
        "factores_base": FACTOR_OBRA, "factores_alternos": FACTOR_OBRA_SENSIBILIDAD,
        "base": {"criticos_despues": res["totales"]["criticos_despues"],
                 "personas_protegidas": res["totales"]["personas_protegidas"]},
        "alterno": {"criticos_despues": int((ef_sens["nivel_despues"] == "crítico").sum()),
                    "personas_protegidas": int(pl["num_personas"].where(prot_s, 0).sum()),
                    "vulnerables_protegidos": int(round(pl["vulnerables"].where(prot_s, 0).sum()))}}
    res["totales"]["inmuebles_sin_zona_excluidos"] = sin_zona
    plan.attrs["seguimiento_inicial"] = {i: (SEGUIMIENTO_R1 if r == "R1" else SEGUIMIENTO_INICIAL)
                                         for i, r in regla.items()}
    return plan


def _resumen(plan, pl, prior, rango, obra, fam_zona, califica, meta, costos, segundos, comp) -> dict:
    antes, despues = int(pl["critico_antes"].sum()), int(pl["critico_despues"].sum())
    costo = int(plan["costo_estimado"].sum())
    prot = int(pl["pers_prot"].sum())
    ca = pl["nivel"].isin(["crítico", "alto"])
    por_medida = {}
    for med in sorted(plan["medida"].unique(), key=ORDEN_MEDIDA.get):
        p = plan[plan["medida"] == med]
        por_medida[med] = {"inmuebles": int(p["inmuebles"].sum()), "personas": int(p["personas"].sum()),
                           "personas_vulnerables": int(p["personas_vulnerables"].sum()),
                           "costo": int(p["costo_estimado"].sum()), "criticos_antes": int(p["criticos_antes"].sum()),
                           "criticos_despues": int(p["criticos_despues"].sum())}
    zonas = []
    for z in sorted(rango, key=rango.get):
        s = pl[pl["id_zona"] == z]
        pz = plan[plan["id_zona"] == z]
        a, d = int(s["critico_antes"].sum()), int(s["critico_despues"].sum())
        pp, cz = int(s["pers_prot"].sum()), int(pz["costo_estimado"].sum())
        cas = s["nivel"].isin(["crítico", "alto"])
        zonas.append({
            "id_zona": z, "posicion": rango[z], "prioridad": round(float(prior[z]), 2), "tipo_amenaza": fam_zona.get(z),
            "inmuebles": len(s), "criticos_antes": a, "criticos_despues": d, "reduccion_pct": _pct(a, d),
            "bajan_de_nivel": int(s["baja_nivel"].sum()), "personas_protegidas": pp,
            "vulnerables_protegidos": int(round(s["vul_prot"].sum())), "costo": cz,
            "costo_por_persona_protegida": round(cz / pp) if pp else None,
            "zona_con_obra": bool(obra[z]["costo"]), "obra": obra[z]["obra"],
            "obra_cantidad": round(obra[z]["cantidad"], 1) if obra[z]["cantidad"] else None,
            "obra_unidad": obra[z]["unidad"], "obra_costo": int(round(obra[z]["costo"])), "alerta_costo": None,
            "justificacion": {
                "riesgo_ponderado": round(float(comp.at[z, "riesgo_ponderado"]), 2),
                "eventos": int(round(float(comp.at[z, "eventos"]))),
                "aporte_eventos": round(float(comp.at[z, "aporte_eventos"]), 2),
                "prioridad": round(float(prior[z]), 2),
                "por_nivel": {n: int((s["nivel"] == n).sum()) for n in ("crítico", "alto", "medio", "bajo")},
                "puntaje_medio": round(float(s["puntaje"].mean()), 1), "puntaje_max": round(float(s["puntaje"].max()), 1),
                "califica_obra": bool(califica.get(z, False)), "zonas_total": len(rango)},
            "poblacion": {
                "personas": int(round(s["num_personas"].sum())),
                "personas_critico_alto": int(round(s.loc[cas, "num_personas"].sum())),
                "vulnerables_critico_alto": int(round(s.loc[cas, "vulnerables"].sum())),
                "menores_cinco_critico_alto": int(round(s.loc[cas, "menores_5"].sum())),
                "adultos_mayores_critico_alto": int(round(s.loc[cas, "adultos_mayores"].sum())),
                "discapacidad_critico_alto": int(round(s.loc[cas, "personas_discapacidad"].sum())),
                "personas_protegidas": pp, "vulnerables_protegidos": int(round(s["vul_prot"].sum()))}})
    mvr = []
    for z in sorted(rango, key=rango.get):
        s = pl[pl["id_zona"] == z]
        r1, r2 = s[s["regla"] == "R1"], s[s["regla"] == "R2"]
        if not len(r1) and not len(r2):
            continue
        costo_mit = int(obra[z]["costo"] + costos["mejoramiento"]["cop"] * int((s["mejora"] & (s["regla"] == "R2")).sum()))
        cpi_mit = round(costo_mit / len(r2)) if len(r2) else None
        cpi_reub = int(costos["reubicacion"]["cop"])
        veces = round(cpi_mit / cpi_reub, 1) if cpi_mit and cpi_mit > cpi_reub else None
        alerta = (f"mitigar cuesta {str(veces).replace('.', ',')} veces más que reubicar por inmueble"
                  if veces else None)
        mvr.append({"id_zona": z, "inmuebles_reubicar": len(r1), "costo_reubicar": int(cpi_reub * len(r1)),
                    "inmuebles_mitigar": len(r2), "costo_mitigar": costo_mit, "costo_por_inmueble_mitigar": cpi_mit,
                    "costo_si_se_reubicara_lo_mitigado": int(cpi_reub * len(r2)),
                    "costo_por_inmueble_reubicar": cpi_reub, "alerta_costo": alerta})
        for zz in zonas:
            if zz["id_zona"] == z:
                zz["alerta_costo"] = alerta
    cost_medida = {k: int(plan[k].sum()) for k in ("costo_reubicacion", "costo_mejoramiento", "costo_obra", "costo_visitas")}
    return {
        "version": VERSION_RESUMEN,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "segundos": round(segundos, 2),
        "totales": {
            "inmuebles": int(len(pl)), "grupos": int(len(plan)), "zonas": int(pl["id_zona"].nunique()),
            "por_medida": por_medida, "criticos_antes": antes, "criticos_despues": despues,
            "reduccion_pct": _pct(antes, despues), "inmuebles_bajan_de_nivel": int(pl["baja_nivel"].sum()),
            "criticos_y_altos_antes": int(ca.sum()),
            "criticos_y_altos_despues": int(pl["nivel_despues"].isin(["crítico", "alto"]).sum()),
            "personas_protegidas": prot, "vulnerables_protegidos": int(round(pl["vul_prot"].sum())),
            "costo_total": costo, "costo_por_persona_protegida": round(costo / prot) if prot else None},
        "indicadores_vulnerables": {
            "personas_en_riesgo_critico_alto": int(pl.loc[ca, "num_personas"].sum()),
            "vulnerables_en_riesgo_critico_alto": int(round(pl.loc[ca, "vulnerables"].sum())),
            "vulnerables_protegidos": int(round(pl["vul_prot"].sum())),
            "vulnerables_sin_proteger": int(round(pl.loc[ca, "vulnerables"].sum() - pl["vul_prot"].sum()))},
        "zonas": zonas,
        "costos": {"por_medida": cost_medida, "por_zona": {z["id_zona"]: z["costo"] for z in zonas},
                   "por_persona_protegida": {"total": round(costo / prot) if prot else None,
                                             "por_zona": {z["id_zona"]: z["costo_por_persona_protegida"] for z in zonas}},
                   "mitigar_vs_reubicar": mvr,
                   "unitarios": {k: {"intervencion": v["nombre"], "unidad": v["unidad"], "cop": int(v["cop"])}
                                 for k, v in costos.items()}},
        "modelo": {"w1": meta["w1_usado"], "w2": meta["w2_usado"], "umbrales": meta["umbrales_nivel"]},
        "reglas": {k: {"medida": v[0], "texto": v[1]} for k, v in REGLAS.items()},
        "supuestos": SUPUESTOS,
    }


# ---- Entradas: base de datos y CSV ---------------------------------------------------------------
def _geometrias_db(db: Session) -> dict[str, dict]:
    from geoalchemy2.shape import to_shape
    from shapely.ops import unary_union
    from api import modelos as m
    por_zona: dict[str, list] = {}
    for z in db.scalars(select(m.Zona)).all():
        if z.geom is not None:
            por_zona.setdefault(z.id_zona, []).append(to_shape(z.geom))
    cauces = [(c.id_zona, to_shape(c.geom)) for c in db.scalars(select(m.Cauce)).all() if c.geom is not None]
    return medidas_zonas({z: unary_union(gs) for z, gs in por_zona.items()}, cauces)


def _costos_db(db: Session) -> dict[str, dict]:
    from api import modelos as m
    costos = costos_desde_filas((c.medida, c.unidad, c.costo_unitario_cop) for c in db.scalars(select(m.Costo)).all())
    if not all(k in costos for _, k in CLAVES_COSTO):  # tabla vacía o incompleta: archivo de referencia
        costos = {**costos_desde_csv(), **costos} if COSTOS_CSV.exists() else costos
    return costos


def calcular_plan(db: Session, settings, df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Plan con los datos de la base. Si no se da `df` (resultado del modelo, corrida ligera), lo calcula."""
    inm, ev, zon, hog, params, w_fijados = modelo._leer_datos(db, settings)
    if df is None:
        df = modelo.calcular_desde_datos(inm, ev, zon, hog, params, w_fijados, ligero=True)
    return calcular_desde_datos(df, inm, hog, _geometrias_db(db), _costos_db(db))


def datos_csv(directorio: Path = DIR_PROCESADOS):
    """(inm, ev, zon, hog, geos) desde data/processed, para pruebas y verificación sin base de datos."""
    from shapely.geometry import shape
    from shapely.ops import unary_union
    inm = pd.read_csv(directorio / "inmuebles_limpios.csv").set_index("id_inmueble")
    ev = pd.read_csv(directorio / "eventos_limpios.csv")
    hog = pd.read_csv(directorio / "hogares_limpios.csv")
    gj = json.loads((directorio / "zonas_amenaza.geojson").read_text(encoding="utf-8"))
    zon, polis, cauces = {}, {}, []
    for f in gj["features"]:
        p, g = f["properties"], shape(f["geometry"])
        if p.get("elemento") == "cauce":
            cauces.append((p.get("id_zona"), g))
        else:
            zon[p["id_zona"]] = p.get("tipo_amenaza")
            polis.setdefault(p["id_zona"], []).append(g)
    geos = medidas_zonas({z: unary_union(gs) for z, gs in polis.items()}, cauces)
    return inm, ev, zon, hog, geos


def calcular_desde_csv(directorio: Path = DIR_PROCESADOS, costos: dict | None = None) -> pd.DataFrame:
    inm, ev, zon, hog, geos = datos_csv(directorio)
    df = modelo.calcular_desde_datos(inm, ev, zon, hog, {}, False, ligero=True)
    return calcular_desde_datos(df, inm, hog, geos, costos or costos_desde_csv())


# ---- Persistencia ------------------------------------------------------------------------------
COLUMNAS_TABLA = ["orden", "id_zona", "medida", "regla", "inmuebles", "personas", "personas_vulnerables",
                  "criticos_antes", "criticos_despues", "costo_estimado"]
CLAVE_PLAN_META = "plan_meta"
CLAVE_PLAN_INMUEBLES = "plan_inmuebles"  # id_inmueble -> [regla, medida, nivel_despues, puntaje_despues]


def sembrar_seguimiento(db: Session, estados: dict[str, str]) -> int:
    """Estado inicial solo para inmuebles sin historial (nunca pisa datos de campo). Devuelve cuántos creó."""
    from api import modelos as m
    if not inspect(db.get_bind()).has_table(m.Seguimiento.__tablename__):
        return 0
    con_estado = set(db.scalars(select(m.Seguimiento.id_inmueble).distinct()).all())
    nuevos = [m.Seguimiento(id_inmueble=i, estado=e,
                            nota="Estado inicial del plan de prevención (R1)." if e == SEGUIMIENTO_R1
                            else "Estado inicial del plan de prevención.")
              for i, e in estados.items() if i not in con_estado]
    db.add_all(nuevos)
    return len(nuevos)


def guardar_plan(db: Session, plan: pd.DataFrame, directorio: Path | None = DIR_SALIDAS) -> None:
    """Reemplaza plan_prevencion, guarda el resumen en `parametros` ('plan_meta'), siembra el seguimiento y quita la
    marca de «plan desactualizado», todo en una transacción. Con `directorio` escribe plan_prevencion.csv y
    plan_meta.json (solo agregados)."""
    from api import modelos as m
    from api.carga import CLAVE_PLAN_DESACTUALIZADO
    filas = plan[COLUMNAS_TABLA].astype(object).where(plan[COLUMNAS_TABLA].notna(), None)
    db.execute(delete(m.PlanPrevencion))
    db.add_all(m.PlanPrevencion(**{k: (v.item() if hasattr(v, "item") else v) for k, v in r.items()})
               for r in filas.to_dict("records"))
    db.execute(delete(m.Parametro).where(m.Parametro.clave == CLAVE_PLAN_DESACTUALIZADO))
    resumen = plan.attrs["resumen"]
    db.merge(m.Parametro(clave=CLAVE_PLAN_META, valor=resumen))
    por_inmueble = plan.attrs.get("inmuebles")
    if por_inmueble is not None:  # medida y efecto por inmueble (para la lista y la ficha); sin datos de hogares
        db.merge(m.Parametro(clave=CLAVE_PLAN_INMUEBLES, valor={
            str(r.id_inmueble): [r.regla, r.medida, r.nivel_despues,
                                 None if pd.isna(r.puntaje_despues) else round(float(r.puntaje_despues), 1)]
            for r in por_inmueble.itertuples(index=False)}))
    sembrar_seguimiento(db, plan.attrs.get("seguimiento_inicial", {}))
    db.commit()
    if directorio is not None:
        escribir_archivos(plan, directorio)


def escribir_archivos(plan: pd.DataFrame, directorio: Path) -> None:
    directorio.mkdir(parents=True, exist_ok=True)
    plan.to_csv(directorio / "plan_prevencion.csv", index=False, encoding="utf-8")
    (directorio / "plan_meta.json").write_text(
        json.dumps(plan.attrs["resumen"], ensure_ascii=False, indent=2, default=float), encoding="utf-8")


def main() -> int:
    from api.config import get_settings
    from api.db import crear_esquema, crear_fabrica, crear_motor
    settings = get_settings()
    motor = crear_motor(settings)
    crear_esquema(motor)
    with crear_fabrica(motor)() as db:
        plan = calcular_plan(db, settings)
        guardar_plan(db, plan)
    t = plan.attrs["resumen"]["totales"]
    print(f"Plan calculado: {t['grupos']} grupos; críticos {t['criticos_antes']} -> {t['criticos_despues']}; "
          f"costo {t['costo_total']:,} COP")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
