"""Modelo de riesgo F1: Riesgo = A x (w1.VF + w2.VS) x E, con cada componente en 0..1.

Funciones puras (una por componente) más `calcular(db, settings)` y `guardar(db, df)`.
Método y fuentes: docs/modelo.md. Los datos de hogares están cifrados en la base: se descifran
solo en memoria dentro de `calcular`, se agregan por inmueble y nunca se registran ni se exportan.
"""
from __future__ import annotations

import json
import logging
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

RAIZ = Path(__file__).resolve().parents[1]
DIR_PROCESADOS = RAIZ / "data" / "processed"
# Las salidas van a data/salidas, no a data/processed: esa carpeta es la entrada de api.carga (y de las
# pruebas), y unos resultados ahí se cargarían como si fueran datos.
DIR_SALIDAS = RAIZ / "data" / "salidas"
ANIO_INICIO = 2015

# ---- Constantes del método --------------------------------------------------------------
W_AMENAZA = {"a0": 0.40, "f": 0.30, "i": 0.30}
A0_NIVEL = {"baja": 25.0, "media": 60.0, "alta": 100.0}
A0_DEFECTO = 60.0  # nivel faltante o desconocido: media (conservador), con bandera

W_FISICA = {"mat": 0.25, "est": 0.25, "ocu": 0.15, "ev": 0.15, "prot": 0.10, "nueva": 0.10}
MATERIAL = {"concreto": 0.0, "bloque": 0.0, "mixto": 0.5, "bahareque": 0.7, "madera": 0.8, "recuperad": 1.0}
MATERIAL_DEFECTO = 0.7   # desconocido: como bahareque (conservador), con bandera
ESTADO = {"bueno": 0.0, "regular": 0.5, "malo": 1.0}
ESTADO_DEFECTO = 0.5
OCUPACION_DEFECTO = 0.5  # categoría no reconocida o vacía (formal=0, informal=1)
PROTECCION_DEFECTO = 0.5  # dato de alcantarillado / muro vacío donde sí aplica

W_SOCIAL = {"d": 0.50, "s": 0.35, "t": 0.15}
SISBEN = {"a": 5, "b": 4, "c": 3, "d": 1}          # "sin encuesta" y otros: desconocido (se omite)
TENENCIA = {"propia": 1, "arriendo": 3, "arrendad": 3, "familiar": 3, "cedid": 3, "posesion": 5}

FAMILIAS = {"inundacion": ("inund", "encharc", "arrastre"),
            "deslizamiento": ("desliz", "agriet", "muro"),
            "incendio_forestal": ("incendio",)}

PISO_W2 = 0.3
PESOS_DEFECTO = (0.6, 0.4)
UMBRALES_DEFECTO = {"medio": 20.0, "alto": 35.0, "critico": 50.0}
COLUMNAS_SALIDA = ["id_inmueble", "puntaje", "nivel", "posicion", "amenaza", "vuln_fisica",
                   "vuln_social", "exposicion", "top_variables"]


# ---- Utilidades -------------------------------------------------------------------------
def normalizar(valor) -> str:
    """Minúsculas, sin tildes ni espacios sobrantes; None/NaN -> ''."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return ""
    s = unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


def _mapear(valor, tabla: dict, defecto):
    """Busca por prefijo/subcadena en `tabla`. Devuelve (valor, reconocido)."""
    n = normalizar(valor)
    for clave, v in tabla.items():
        if n and clave in n:
            return v, True
    return defecto, False


def familia_evento(tipo_evento) -> str | None:
    n = normalizar(tipo_evento)
    for fam, claves in FAMILIAS.items():
        if any(c in n for c in claves):
            return fam
    return None


def familia_zona(tipo_amenaza) -> str | None:
    n = normalizar(tipo_amenaza).replace(" ", "_")
    return n if n in FAMILIAS else familia_evento(tipo_amenaza)


def nivel_componente(v100) -> str | None:
    """Escala de 5 pasos del diamante (0..100)."""
    if v100 is None or (isinstance(v100, float) and np.isnan(v100)):
        return None
    return ("muy baja", "baja", "media", "alta", "muy alta")[min(int(v100 // 20), 4)]


def nivel(puntaje: float, umbrales: dict | None = None) -> str:
    u = {**UMBRALES_DEFECTO, **(umbrales or {})}
    if puntaje >= u["critico"]:
        return "crítico"
    if puntaje >= u["alto"]:
        return "alto"
    if puntaje >= u["medio"]:
        return "medio"
    return "bajo"


def spearman(x, y) -> float | None:
    """Correlación de Spearman con rangos promedio (numpy); None si no hay variación."""
    x, y = pd.Series(x, dtype=float), pd.Series(y, dtype=float)
    ok = x.notna() & y.notna()
    if ok.sum() < 3:
        return None
    rx, ry = x[ok].rank(method="average").to_numpy(), y[ok].rank(method="average").to_numpy()
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


# ---- Amenaza ----------------------------------------------------------------------------
def amenaza_sitio(niveles: pd.Series) -> tuple[pd.Series, pd.Series]:
    """A0 (0..100) desde nivel_amenaza del inmueble. Devuelve (A0, bandera de valor por defecto)."""
    n = niveles.map(normalizar)
    a0 = n.map(A0_NIVEL)
    bandera = a0.isna()
    return a0.fillna(A0_DEFECTO), bandera


def frecuencia_zona(eventos: pd.DataFrame, zonas: pd.DataFrame, anios: int) -> pd.Series:
    """F por zona (0..100): eventos/año de su familia de amenaza, min-max entre zonas de la misma
    familia; si todas valen lo mismo, 50. `zonas`: index id_zona, columna `familia`."""
    zonas = zonas.rename_axis(None)
    ev = eventos.assign(familia=eventos["tipo_evento"].map(familia_evento))
    conteo = (ev.merge(zonas[["familia"]].rename(columns={"familia": "fam_zona"}), left_on="id_zona",
                       right_index=True).query("familia == fam_zona").groupby("id_zona").size())
    nz = conteo.reindex(zonas.index).fillna(0)
    fz = nz / max(anios, 1)
    out = pd.Series(50.0, index=zonas.index)
    for fam in zonas["familia"].dropna().unique():
        idx = zonas.index[zonas["familia"] == fam]
        lo, hi = fz[idx].min(), fz[idx].max()
        out[idx] = 50.0 if hi == lo else 100.0 * (fz[idx] - lo) / (hi - lo)
    return out.rename("F")


def impacto_zona(eventos: pd.DataFrame, zonas: pd.DataFrame, viviendas: pd.Series,
                 personas: pd.Series) -> tuple[pd.Series, pd.Series]:
    """I por zona (0..100): por evento 100*(Ha+Hd+Pa+Ph)/4 con proporciones vs totales de la zona
    (cada una acotada a 1); Iz = 0.5*media + 0.5*máximo. Sin eventos -> 0 (devuelve también la bandera)."""
    zonas = zonas.rename_axis(None)
    ev = eventos.assign(familia=eventos["tipo_evento"].map(familia_evento))
    ev = ev.merge(zonas[["familia"]].rename(columns={"familia": "fam_zona"}), left_on="id_zona", right_index=True)
    ev = ev[ev["familia"] == ev["fam_zona"]].copy()
    v, p = viviendas.reindex(ev["id_zona"]).to_numpy(), personas.reindex(ev["id_zona"]).to_numpy()

    def prop(col, tot):
        return np.clip(np.divide(ev[col].fillna(0).astype(float).to_numpy(), np.asarray(tot, float), out=np.zeros(len(ev)), where=np.asarray(tot, float) > 0), 0, 1)
    ev["ie"] = 100.0 * (prop("viviendas_afectadas", v) + prop("viviendas_destruidas", v)
                        + prop("personas_afectadas", p) + prop("personas_heridas", p)) / 4.0
    g = ev.groupby("id_zona")["ie"]
    iz = (0.5 * g.mean() + 0.5 * g.max()).reindex(zonas.index)
    sin_eventos = iz.isna()
    return iz.fillna(0.0).rename("I"), sin_eventos.rename("sin_eventos")


def recurrencia_zona(eventos: pd.DataFrame, zonas: pd.DataFrame) -> dict[str, float | None]:
    """D (solo explicación, no entra en A): mediana de días entre eventos; None con menos de 2 eventos."""
    zonas = zonas.rename_axis(None)
    ev = eventos.assign(familia=eventos["tipo_evento"].map(familia_evento))
    ev = ev.merge(zonas[["familia"]].rename(columns={"familia": "fam_zona"}), left_on="id_zona", right_index=True)
    ev = ev[ev["familia"] == ev["fam_zona"]]
    out: dict[str, float | None] = {}
    for z in zonas.index:
        f = pd.to_datetime(ev.loc[ev["id_zona"] == z, "fecha"]).sort_values()
        out[str(z)] = float(f.diff().dt.days.dropna().median()) if len(f) >= 2 else None
    return out


# ---- Vulnerabilidad física ----------------------------------------------------------------
def vuln_fisica(inm: pd.DataFrame) -> pd.DataFrame:
    """Términos 0..1 de VF, VF total y VF' (sin eventos_previos, renormalizada). Banderas por categoría no reconocida."""
    mat = inm["material_predominante"].map(lambda v: _mapear(v, MATERIAL, MATERIAL_DEFECTO))
    est = inm["estado_estructural"].map(lambda v: _mapear(v, ESTADO, ESTADO_DEFECTO))
    ocu_n = inm["tipo_ocupacion"].map(normalizar)
    t_ocu = ocu_n.map(lambda n: 1.0 if any(k in n for k in ("informal", "invas", "ilegal")) else
                      (0.0 if "formal" in n else OCUPACION_DEFECTO))
    fam = inm["tipo_amenaza"].map(familia_zona)

    def proteccion(fila):
        if fila["fam"] == "inundacion":
            v = fila["alc"]
            return PROTECCION_DEFECTO if pd.isna(v) else (0.0 if bool(v) else 1.0)
        if fila["fam"] == "deslizamiento":
            v = fila["muro"]
            return PROTECCION_DEFECTO if pd.isna(v) else (0.0 if bool(v) else 1.0)
        return 0.0
    aux = pd.DataFrame({"fam": fam, "alc": inm["tiene_alcantarillado"], "muro": inm["tiene_muro_contencion"]})
    t = pd.DataFrame({
        "mat": mat.map(lambda x: x[0]), "est": est.map(lambda x: x[0]), "ocu": t_ocu,
        "ev": (inm["eventos_previos"].fillna(0).clip(upper=4) / 4.0),
        "prot": aux.apply(proteccion, axis=1),
        "nueva": (inm["construccion_nueva"].fillna(False).astype(bool) & inm["sin_visita"].fillna(False).astype(bool)).astype(float),
    }, index=inm.index)
    vf = sum(W_FISICA[k] * t[k] for k in W_FISICA)
    vf_sin = sum(W_FISICA[k] * t[k] for k in W_FISICA if k != "ev") / (1 - W_FISICA["ev"])
    t["vf"], t["vf_sin_eventos"] = vf, vf_sin
    t["cat_desconocida"] = ~(mat.map(lambda x: x[1]) & est.map(lambda x: x[1])) | ocu_n.map(
        lambda n: not any(k in n for k in ("informal", "invas", "ilegal", "formal")))
    return t


# ---- Vulnerabilidad social ----------------------------------------------------------------
def _clase_proporcion(p: pd.Series) -> pd.Series:
    """0 %->1, <=5 %->2, <=10 %->3, <=20 %->4, >20 %->5 (reclasificación del informe de vulnerabilidad social)."""
    return pd.Series(np.select([p <= 0, p <= 0.05, p <= 0.10, p <= 0.20], [1, 2, 3, 4], 5), index=p.index).where(p.notna())


def vuln_social_hogar(hog: pd.DataFrame) -> pd.DataFrame:
    """Por hogar: términos ponderados (0..1) vs_d, vs_s, vs_t y vs_h. Indicadores ausentes se omiten y los
    pesos 0.50/0.35/0.15 se renormalizan. Entrada: id_inmueble, num_personas, menores_5, adultos_mayores,
    personas_discapacidad, grupo_sisben, tenencia (ya descifrados, solo en memoria)."""
    n = pd.to_numeric(hog["num_personas"], errors="coerce")
    n = n.where(n > 0)
    clases = [_clase_proporcion(pd.to_numeric(hog[c], errors="coerce") / n)
              for c in ("menores_5", "adultos_mayores", "personas_discapacidad")]
    d = pd.concat(clases, axis=1).mean(axis=1)  # media de las clases disponibles
    s = hog["grupo_sisben"].map(lambda v: SISBEN.get(normalizar(v), np.nan))  # "sin encuesta" -> desconocido
    t = hog["tenencia"].map(lambda v: _mapear(v, TENENCIA, np.nan)[0])
    ind = pd.DataFrame({"d": d, "s": s, "t": t}, index=hog.index)
    disp = ind.notna()
    peso_total = sum(disp[k] * W_SOCIAL[k] for k in W_SOCIAL)
    out = pd.DataFrame(index=hog.index)
    for k in W_SOCIAL:
        out[f"vs_{k}"] = ((W_SOCIAL[k] / peso_total.where(peso_total > 0)) * (ind[k] - 1) / 4.0).where(disp[k], 0.0)
    out["vs_h"] = out[["vs_d", "vs_s", "vs_t"]].sum(axis=1).where(peso_total > 0)
    out["id_inmueble"], out["peso"] = hog["id_inmueble"], n.fillna(1.0)
    return out


def vuln_social_inmueble(vs_hogar: pd.DataFrame, ids: pd.Index) -> pd.DataFrame:
    """VS del inmueble = media de sus hogares ponderada por personas. Sin hogares: 0 con bandera."""
    h = vs_hogar.dropna(subset=["vs_h"])
    cols = ["vs_d", "vs_s", "vs_t", "vs_h"]
    pesado = h[cols].mul(h["peso"], axis=0).assign(peso=h["peso"], id_inmueble=h["id_inmueble"])
    g = pesado.groupby("id_inmueble").sum()
    res = g[cols].div(g["peso"], axis=0).reindex(ids)
    res["sin_vs"] = res["vs_h"].isna()
    res = res.fillna(0.0)
    res["vs"] = res["vs_h"]
    return res.drop(columns="vs_h")


E_SIN_PERSONAS_ACTIVO = 0.2  # sin personas pero con uso comercial, mixto o institucional


def exposicion(personas: pd.Series, uso: pd.Series | None = None) -> pd.Series:
    """E = 0,4 + 0,6·min(personas,8)/8; sin personas: 0, salvo uso comercial, mixto o institucional (0,2)."""
    p = personas.fillna(0).clip(lower=0)
    e = (0.4 + 0.6 * p.clip(upper=8) / 8.0).where(p > 0, 0.0)
    if uso is not None:
        activo = uso.map(normalizar).map(lambda u: any(k in u for k in ("comerc", "mixto", "institu")))
        e = e.where(~((p <= 0) & activo), E_SIN_PERSONAS_ACTIVO)
    return e


def auc(puntajes, etiquetas) -> float | None:
    """AUC por rangos (Mann-Whitney): probabilidad de que un positivo puntúe más que un negativo."""
    y = np.asarray(etiquetas, bool)
    r = pd.Series(puntajes, dtype=float).rank(method="average").to_numpy()
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return None
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def calibrar_umbrales(p: pd.Series) -> dict:
    """crítico >= P95, alto >= P80, medio >= P50 del puntaje, redondeados a 1 decimal."""
    return {"medio": round(float(p.quantile(0.50)), 1), "alto": round(float(p.quantile(0.80)), 1),
            "critico": round(float(p.quantile(0.95)), 1)}


def puntaje(a, vf, vs, e, w1: float, w2: float):
    """Riesgo 0..100 con componentes en 0..1."""
    return 100.0 * a * (w1 * vf + w2 * vs) * e


# ---- Estimación de w1 y w2 -----------------------------------------------------------------
def _poisson_no_negativo(y: np.ndarray, X: np.ndarray, iteraciones: int = 400) -> np.ndarray:
    """Poisson con enlace identidad y coeficientes >= 0 por actualización multiplicativa (ML-EM):
    b_j <- b_j * sum_i(x_ij * y_i / mu_i) / sum_i(x_ij). Conserva b >= 0 y no baja la verosimilitud."""
    b = np.ones(X.shape[1])
    suma = X.sum(axis=0)
    if (suma <= 0).any():
        raise ValueError("columna sin variación")
    for _ in range(iteraciones):
        mu = np.maximum(X @ b, 1e-12)
        b = b * (X.T @ (y / mu)) / suma
    return b


def estimar_pesos(y, x1, x2, remuestreos: int = 200, semilla: int = 0) -> dict:
    """w1 = b1/(b1+b2) con Poisson no negativo sobre X1=A'.VF'.E y X2=A'.VS.E; IC95 % por bootstrap."""
    y, X = np.asarray(y, float), np.column_stack([x1, x2]).astype(float)
    try:
        b = _poisson_no_negativo(y, X)
        if b.sum() <= 0:
            raise ValueError("coeficientes nulos")
    except (ValueError, FloatingPointError) as exc:
        return {"ok": False, "motivo": str(exc), "beta1": None, "beta2": None, "w1": PESOS_DEFECTO[0], "w1_ic95": None}
    w1 = float(b[0] / b.sum())
    rng, ws = np.random.default_rng(semilla), []
    for _ in range(remuestreos):
        i = rng.integers(0, len(y), len(y))
        try:
            bb = _poisson_no_negativo(y[i], X[i], 150)
            if bb.sum() > 0:
                ws.append(bb[0] / bb.sum())
        except ValueError:
            continue
    ic = [float(np.percentile(ws, 2.5)), float(np.percentile(ws, 97.5))] if len(ws) >= 20 else None
    return {"ok": True, "motivo": "", "beta1": float(b[0]), "beta2": float(b[1]), "w1": w1, "w1_ic95": ic}


def pesos_usados(w1_estimado: float, w_admin: dict | None = None) -> tuple[float, float, str]:
    """Aplica el piso w2 >= 0,3 (Ley 1523); si el administrador fijó pesos, esos mandan."""
    if w_admin:
        return float(w_admin["w1"]), float(w_admin["w2"]), "fijados por el administrador"
    w2 = 1.0 - w1_estimado
    if w2 < PISO_W2:
        return 1.0 - PISO_W2, PISO_W2, f"w2 estimado {w2:.3f} < {PISO_W2}: se aplica el piso normativo"
    return w1_estimado, w2, "estimados con los datos"


# ---- Explicación ------------------------------------------------------------------------------
def _contribuciones(d: pd.DataFrame, w1: float, w2: float) -> list[list[str]]:
    """Aporte de cada variable = puntos que se perderían al anularla (el puntaje es lineal en cada término)."""
    base = (w1 * d["vf"] + w2 * d["vs"]).replace(0, np.nan)
    pts = d["puntaje"]
    cont: dict[str, pd.Series] = {}
    a = d["amenaza"].replace(0, np.nan)
    for k, col in (("a0", "a0"), ("f", "F"), ("i", "I")):
        cont[f"a_{k}"] = pts * W_AMENAZA[k] * d[col] / 100.0 / a
    for k in W_FISICA:
        cont[f"vf_{k}"] = pts * w1 * W_FISICA[k] * d[f"t_{k}"] / base
    for k in W_SOCIAL:
        cont[f"vs_{k}"] = pts * w2 * d[f"vs_{k}"] / base
    cont["e"] = pts * (1 - 0.4 / d["exposicion"].replace(0, np.nan))
    C = pd.DataFrame(cont).fillna(0.0)

    def ent(v) -> int:
        return 0 if v is None or pd.isna(v) else int(v)

    def texto(clave: str, f: dict) -> str:
        return {
            "a_a0": f"amenaza del sitio {normalizar(f['nivel_amenaza']) or 'sin dato'}",
            "a_f": f"zona con {ent(f['n_eventos_zona'])} eventos",
            "a_i": "afectación histórica en la zona",
            "vf_mat": f"material {normalizar(f['material_predominante']) or 'sin dato'}",
            "vf_est": f"estado estructural {normalizar(f['estado_estructural']) or 'sin dato'}",
            "vf_ocu": "ocupación informal",
            "vf_ev": f"{ent(f['eventos_previos'])} eventos previos",
            "vf_prot": "sin alcantarillado" if f["fam"] == "inundacion" else "sin muro de contención",
            "vf_nueva": "construcción nueva sin visita",
            "vs_d": "alta proporción de población vulnerable",
            "vs_s": "hogares con SISBÉN de menores ingresos",
            "vs_t": "tenencia sin título o precaria",
            "e": f"{ent(f['num_personas'])} personas expuestas",
        }[clave]
    filas, claves, valores = d.to_dict("index"), list(C.columns), C.to_numpy()
    salida = []
    for idx, vals in zip(C.index, valores):
        orden = np.argsort(-vals, kind="stable")
        salida.append([texto(claves[j], filas[idx]) for j in orden if vals[j] > 1e-9][:3])
    return salida


# ---- Cálculo completo --------------------------------------------------------------------------
def _leer_datos(db: Session, settings):
    from api import modelos as m
    from api.seguridad import crear_fernet, descifrar
    inm = pd.DataFrame([{c.name: getattr(i, c.name) for c in m.Inmueble.__table__.columns if c.name != "geom"}
                        for i in db.scalars(select(m.Inmueble)).all()]).set_index("id_inmueble")
    pob = {p.id_inmueble: p.num_personas for p in db.scalars(select(m.PoblacionInmueble)).all()}
    inm["num_personas"] = pd.Series(pob).reindex(inm.index)
    zon = {z.id_zona: z.tipo_amenaza for z in db.scalars(select(m.Zona)).all()}
    ev = pd.DataFrame([{c.name: getattr(e, c.name) for c in m.Evento.__table__.columns if c.name != "geom"}
                       for e in db.scalars(select(m.Evento)).all()])
    fernet = crear_fernet(settings)

    def num(dato):
        t = descifrar(fernet, dato)
        try:
            return float(t) if t is not None else np.nan
        except ValueError:
            return np.nan
    hog = pd.DataFrame([{
        "id_inmueble": h.id_inmueble, "num_personas": num(h.num_personas_cifrado),
        "menores_5": num(h.menores_5_cifrado), "adultos_mayores": num(h.adultos_mayores_cifrado),
        "personas_discapacidad": num(h.personas_discapacidad_cifrado),
        "grupo_sisben": descifrar(fernet, h.grupo_sisben_cifrado), "tenencia": descifrar(fernet, h.tenencia_cifrado),
    } for h in db.scalars(select(m.Hogar)).all()])
    params = {p.clave: p.valor for p in db.scalars(select(m.Parametro)).all()}
    fijados = set(db.scalars(select(m.ParametroHistorial.clave).distinct()).all())
    params["_fijados"] = fijados
    return inm, ev, zon, hog, params, "pesos" in fijados


def _validacion_retenida(inm, ev, zon, hog, params) -> dict:
    """Historial de zona y ajuste de w con eventos hasta 2024-12-31; compara con los eventos de 2025-2026 (retenidos)."""
    corte = "2024-12-31"
    d = calcular_desde_datos(inm, ev, zon, hog, {k: v for k, v in params.items() if k != "_fijados"}, False,
                             hasta=corte, validar=False)
    e = ev[~ev["fecha_futura"].fillna(False).astype(bool)] if "fecha_futura" in ev else ev
    e = e[pd.to_datetime(e["fecha"], errors="coerce") > pd.Timestamp(corte)]
    fam = d.groupby("id_zona")["fam"].first()
    e = e.assign(f=e["tipo_evento"].map(familia_evento)).merge(fam.rename("fz"), left_on="id_zona", right_index=True)
    cuenta = e[e["f"] == e["fz"]].groupby("id_zona").size().reindex(fam.index).fillna(0)
    media = d.groupby("id_zona")["puntaje"].mean()
    con_evento = d["id_zona"].map(cuenta).fillna(0) > 0
    return {"corte": corte, "eventos_retenidos": int(cuenta.sum()), "zonas": int(len(cuenta)),
            "zonas_con_evento": int((cuenta > 0).sum()),
            "spearman_zona_puntaje_vs_eventos_2025_2026": spearman(media, cuenta),
            "auc_inmueble_zona_con_evento": auc(d["puntaje"], con_evento),
            "auc_zona_con_evento": auc(media, cuenta > 0),
            "w1_ajustado_hasta_corte": d.attrs["w"][0],
            "nota": "eventos_previos del inmueble no tiene fecha: el objetivo del ajuste de w incluye eventos "
                    "posteriores al corte y el puntaje de esta corrida omite ese término de VF."}


def calcular(db: Session, settings, ligero: bool = False) -> pd.DataFrame:
    """Calcula el modelo para todos los inmuebles. El DataFrame lleva las columnas de resultados_riesgo
    más auxiliares por inmueble (id_zona, a0, F, I, banderas); `df.attrs['meta']` guarda pesos y validación."""
    return calcular_desde_datos(*_leer_datos(db, settings), ligero=ligero)


def calcular_desde_datos(inm: pd.DataFrame, ev: pd.DataFrame, zon: dict, hog: pd.DataFrame,
                         params: dict | None = None, w_fijados: bool = False, hasta: str | None = None,
                         validar: bool = True, ligero: bool = False) -> pd.DataFrame:
    """Núcleo puro de `calcular` (sin base de datos): `inm` indexado por id_inmueble con num_personas,
    `ev` eventos, `zon` {id_zona: tipo_amenaza}, `hog` hogares ya descifrados, `params` parámetros del admin
    (`params['_fijados']`: claves que el administrador cambió alguna vez). Con `ligero` (recálculo desde la API) se omiten el bootstrap y la validación con eventos retenidos. Con `hasta` (fecha ISO) el historial
    de la zona usa solo eventos hasta esa fecha (corrida de validación con eventos retenidos)."""
    params = params or {}
    ev_total = ev
    ev = ev if len(ev) else pd.DataFrame(columns=["id_zona", "tipo_evento", "fecha", "fecha_futura",
                                                  "viviendas_afectadas", "viviendas_destruidas",
                                                  "personas_afectadas", "personas_heridas"])
    if "fecha_futura" in ev:
        ev = ev[~ev["fecha_futura"].fillna(False).astype(bool)]
    if hasta is not None:
        ev = ev[pd.to_datetime(ev["fecha"], errors="coerce") <= pd.Timestamp(hasta)]
    fechas = pd.to_datetime(ev["fecha"], errors="coerce")
    anio_max = int(fechas.dt.year.max()) if fechas.notna().any() else ANIO_INICIO
    anios = anio_max - ANIO_INICIO + 1

    # Zonas: familia de amenaza (tabla de zonas; si falta, la moda de sus inmuebles)
    moda = inm.dropna(subset=["id_zona"]).groupby("id_zona")["tipo_amenaza"].agg(lambda s: s.mode().iat[0] if len(s.mode()) else None)
    zonas = pd.DataFrame({"familia": [familia_zona(zon.get(z) or moda.get(z)) for z in moda.index]}, index=moda.index.rename(None))
    viviendas = inm.groupby("id_zona").size()
    personas = inm.groupby("id_zona")["num_personas"].sum()
    F = frecuencia_zona(ev, zonas, anios)
    I, sin_ev = impacto_zona(ev, zonas, viviendas, personas)
    ev_f = ev.assign(familia=ev["tipo_evento"].map(familia_evento)).merge(
        zonas[["familia"]].rename(columns={"familia": "fz"}), left_on="id_zona", right_index=True)
    n_ev = ev_f[ev_f["familia"] == ev_f["fz"]].groupby("id_zona").size().reindex(zonas.index).fillna(0)

    d = pd.DataFrame(index=inm.index)
    d["id_zona"] = inm["id_zona"]
    d["a0"], bandera_a0 = amenaza_sitio(inm["nivel_amenaza"])
    d["F"], d["I"] = inm["id_zona"].map(F).fillna(0.0), inm["id_zona"].map(I).fillna(0.0)
    d["n_eventos_zona"] = inm["id_zona"].map(n_ev).fillna(0)
    d["amenaza"] = (W_AMENAZA["a0"] * d["a0"] + W_AMENAZA["f"] * d["F"] + W_AMENAZA["i"] * d["I"]) / 100.0
    t = vuln_fisica(inm)
    d["vf"], d["vf_sin"] = t["vf"], t["vf_sin_eventos"]
    for k in W_FISICA:
        d[f"t_{k}"] = t[k]
    vs_h = vuln_social_hogar(hog) if len(hog) else pd.DataFrame(columns=["vs_d", "vs_s", "vs_t", "vs_h", "id_inmueble", "peso"])
    vs = vuln_social_inmueble(vs_h, inm.index)
    d["vs"] = vs["vs"]
    for k in W_SOCIAL:
        d[f"vs_{k}"] = vs[f"vs_{k}"]
    d["exposicion"] = exposicion(inm["num_personas"], inm["uso"] if "uso" in inm else None)
    d["num_personas"], d["eventos_previos"] = inm["num_personas"], inm["eventos_previos"]
    for c in ("nivel_amenaza", "material_predominante", "estado_estructural"):
        d[c] = inm[c]
    d["fam"] = inm["tipo_amenaza"].map(familia_zona)

    # Pesos: estimación sin circularidad (A' = A0, VF' sin eventos_previos), objetivo eventos_previos
    a_p = d["a0"] / 100.0
    est = estimar_pesos(inm["eventos_previos"].fillna(0), a_p * d["vf_sin"] * d["exposicion"],
                        a_p * d["vs"] * d["exposicion"], remuestreos=0 if (ligero or hasta) else 200)
    w1_est = est["w1"]
    w_admin = params.get("pesos") if w_fijados else None
    w1, w2, motivo = pesos_usados(w1_est, w_admin)

    d["puntaje"] = puntaje(d["amenaza"], d["vf"], d["vs"], d["exposicion"], w1, w2)
    if "umbrales_nivel" in params.get("_fijados", ()) and params.get("umbrales_nivel"):
        umbrales, origen_umbrales = params["umbrales_nivel"], "fijados por el administrador"
    else:
        umbrales, origen_umbrales = calibrar_umbrales(d["puntaje"]), "calibrados: P50 / P80 / P95 del puntaje"
    d["nivel"] = d["puntaje"].map(lambda p: nivel(p, umbrales))
    d["posicion"] = d["puntaje"].rank(method="first", ascending=False).astype(int)
    d["top_variables"] = [json.dumps(v, ensure_ascii=False) for v in _contribuciones(d, w1, w2)]

    if hasta is not None:  # corrida de validación: sin eventos_previos (no tiene fecha) en el puntaje
        d["puntaje"] = puntaje(d["amenaza"], d["vf_sin"], d["vs"], d["exposicion"], w1, w2)
        d.attrs["w"] = (w1, w2)
        return d
    # Validación y sensibilidad
    sin_hist = puntaje(a_p, d["vf_sin"], d["vs"], d["exposicion"], w1, w2)
    media_zona = d.groupby("id_zona")["puntaje"].mean()
    sens = []
    for w in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        pz = puntaje(d["amenaza"], d["vf"], d["vs"], d["exposicion"], w, 1 - w).groupby(d["id_zona"]).mean()
        sens.append({"w1": w, "spearman_orden_zonas_vs_usado": spearman(pz, media_zona),
                     "top3_zonas": [str(z) for z in pz.sort_values(ascending=False).index[:3]]})
    cobertura = float(hog[["grupo_sisben", "tenencia"]].notna().all(axis=1).mean()) if len(hog) else 0.0
    meta = {
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_inmuebles": int(len(d)), "anios_cubiertos": anios,
        "w1_estimado": w1_est, "w2_estimado": 1 - w1_est, "beta1": est["beta1"], "beta2": est["beta2"],
        "w1_ic95": est["w1_ic95"], "ajuste_ok": est["ok"], "ajuste_motivo": est["motivo"],
        "w1_usado": w1, "w2_usado": w2, "motivo_pesos": motivo,
        "pesos": {"w1": w1, "w2": w2, "origen": motivo},
        "spearman_en_muestra_optimista_puntaje_vs_eventos_previos": spearman(d["puntaje"], inm["eventos_previos"]),
        "spearman_en_muestra_optimista_sin_historial": spearman(sin_hist, inm["eventos_previos"]),
        "sensibilidad_w1": sens,
        "validacion_retenida": _validacion_retenida(inm, ev_total, zon, hog, params) if (validar and not ligero) else None,
        "ligero": ligero,
        "origen_umbrales": origen_umbrales,
        "niveles": d["nivel"].value_counts().to_dict(),
        "banderas": {"nivel_amenaza_por_defecto": int(bandera_a0.sum()),
                     "categoria_fisica_desconocida": int(t["cat_desconocida"].sum()),
                     "inmuebles_sin_vs": int(vs["sin_vs"].sum()),
                     "zonas_sin_eventos": [str(z) for z in sin_ev.index[sin_ev]]},
        "cobertura_hogares_sisben_tenencia": cobertura,
        "recurrencia_mediana_dias_por_zona": recurrencia_zona(ev, zonas),
        "umbrales_nivel": umbrales,
    }
    out = d.reset_index()
    for c in ("amenaza", "exposicion"):
        out[c] = out[c].round(4)
    out["vuln_fisica"], out["vuln_social"] = d["vf"].round(4).to_numpy(), d["vs"].round(4).to_numpy()
    out["puntaje"] = out["puntaje"].round(2)
    out.attrs["meta"] = meta
    return out


def guardar(db: Session, df: pd.DataFrame, directorio: Path | None = DIR_SALIDAS) -> None:
    """Reemplaza resultados_riesgo y quita la marca de «resultados desactualizados». Si ya hay un plan de
    prevención (se calculó con resultados anteriores), el plan queda marcado como desactualizado hasta que
    se recalcule (F2). Guarda los umbrales y pesos vigentes en `parametros` ('modelo_meta') y, con
    `directorio`, escribe resultados_riesgo.csv y modelo_meta.json. Ninguna columna de hogares."""
    from sqlalchemy import func
    from api import modelos as m
    from api.carga import CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO
    filas = df[COLUMNAS_SALIDA].astype(object).where(df[COLUMNAS_SALIDA].notna(), None)
    db.execute(delete(m.ResultadoRiesgo))
    db.add_all(m.ResultadoRiesgo(**{k: (v.item() if hasattr(v, "item") else v) for k, v in r.items()})
               for r in filas.to_dict("records"))
    db.execute(delete(m.Parametro).where(m.Parametro.clave == CLAVE_DESACTUALIZADO))
    if db.scalar(select(func.count()).select_from(m.PlanPrevencion)):
        db.merge(m.Parametro(clave=CLAVE_PLAN_DESACTUALIZADO, valor={"desde": m.ahora().isoformat()}))
    meta = df.attrs.get("meta", {})
    db.merge(m.Parametro(clave="modelo_meta", valor={
        "umbrales": meta.get("umbrales_nivel"), "origen_umbrales": meta.get("origen_umbrales"),
        "pesos": meta.get("pesos"), "fecha": meta.get("fecha"), "niveles": meta.get("niveles")}))
    db.commit()
    if directorio is not None:
        escribir_archivos(df, directorio)


def escribir_archivos(df: pd.DataFrame, directorio: Path) -> None:
    """resultados_riesgo.csv (sin columnas de hogares) y modelo_meta.json (pesos y validación). En una
    corrida ligera se conservan la validación y el IC de w1 de la última corrida completa."""
    directorio.mkdir(parents=True, exist_ok=True)
    df[COLUMNAS_SALIDA].sort_values("posicion").to_csv(directorio / "resultados_riesgo.csv", index=False, encoding="utf-8")
    meta = dict(df.attrs.get("meta", {}))
    ruta = directorio / "modelo_meta.json"
    if meta.get("ligero") and ruta.exists():
        try:
            previa = json.loads(ruta.read_text(encoding="utf-8"))
            for k in ("validacion_retenida", "w1_ic95"):
                if previa.get(k) is not None:
                    meta[k] = previa[k]
        except ValueError:
            pass
    ruta.write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=float), encoding="utf-8")


def main() -> int:
    from api.config import get_settings
    from api.db import crear_esquema, crear_fabrica, crear_motor
    settings = get_settings()
    motor = crear_motor(settings)
    crear_esquema(motor)
    with crear_fabrica(motor)() as db:
        df = calcular(db, settings)
        guardar(db, df)
    print(f"Modelo calculado: {len(df)} inmuebles; niveles {df.attrs['meta']['niveles']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
