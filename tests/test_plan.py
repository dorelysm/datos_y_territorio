"""Plan de prevención F2 (pipeline/plan.py): funciones puras con valores calculados a mano. Sin base de datos."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline import plan as p

W1 = W2 = 0.5
UMBRALES = {"medio": 20.0, "alto": 35.0, "critico": 50.0}


def _f(**kw):
    """Inmueble crítico de base: cumple todo R1 salvo que se cambie algo."""
    base = {"nivel": "crítico", "nivel_amenaza": "alta", "pendiente_terreno_pct": 46.0, "distancia_cauce_m": 100.0,
            "estado_estructural": "malo", "material_predominante": "concreto",
            "construccion_nueva": False, "sin_visita": False, "dato_imputado": False}
    base.update(kw)
    return base


# ---------------------------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------------------------
def test_r1_limites_de_pendiente_y_distancia():
    assert p.asignar_medida(_f(), False) == "R1"
    # pendiente exactamente 45 no es "> 45"; con distancia 100 m ya no es no mitigable
    assert p.asignar_medida(_f(pendiente_terreno_pct=45.0), True) == "R2"
    assert p.asignar_medida(_f(pendiente_terreno_pct=45.1), True) == "R1"
    # distancia exactamente 30 no es "< 30"; 29.9 sí (pendiente baja para aislar el criterio)
    assert p.asignar_medida(_f(pendiente_terreno_pct=10.0, distancia_cauce_m=30.0), True) == "R2"
    assert p.asignar_medida(_f(pendiente_terreno_pct=10.0, distancia_cauce_m=29.9), True) == "R1"
    # dato faltante = no cumple
    assert p.asignar_medida(_f(pendiente_terreno_pct=np.nan, distancia_cauce_m=None), False) == "R2b"


def test_r1_exige_critico_amenaza_alta_y_estado_malo_o_material_precario():
    assert p.asignar_medida(_f(nivel="alto"), False) == "R2b"            # alto nunca es R1
    assert p.asignar_medida(_f(nivel_amenaza="media"), False) == "R2b"
    # ni estado malo ni material precario -> no R1
    assert p.asignar_medida(_f(estado_estructural="regular"), False) == "R2b"
    # material precario aunque el estado sea bueno
    for mat in ("Bahareque", "madera", "Materiales recuperados"):
        assert p.asignar_medida(_f(estado_estructural="bueno", material_predominante=mat), False) == "R1"


def test_r2_concentracion_r2b_individual_r3_r4():
    assert p.asignar_medida(_f(nivel="alto"), True) == "R2"
    assert p.asignar_medida(_f(nivel="alto"), False) == "R2b"
    assert p.asignar_medida(_f(nivel="alto", sin_visita=True), False) == "R3"
    assert p.asignar_medida(_f(nivel="medio", sin_visita=True), False) == "R3"
    assert p.asignar_medida(_f(nivel="bajo", dato_imputado=True), True) == "R3"
    assert p.asignar_medida(_f(nivel="medio", construccion_nueva=True), False) == "R3"
    assert p.asignar_medida(_f(nivel="medio"), True) == "R4"
    assert p.asignar_medida(_f(nivel="bajo", construccion_nueva=np.nan, sin_visita=np.nan), False) == "R4"


def test_la_primera_regla_que_cumple_gana():
    todo = _f(sin_visita=True, construccion_nueva=True)
    assert p.asignar_medida(todo, True) == "R1"          # R1 antes que R2 y R3
    assert p.asignar_medida(_f(nivel_amenaza="media", sin_visita=True), True) == "R2"  # R2 antes que R3
    assert p.asignar_medida(_f(nivel_amenaza="media", sin_visita=True), False) == "R3"  # R3 antes que R2b


def _zona(id_zona, n, n_ca, fam="deslizamiento"):
    niveles = ["crítico"] * n_ca + ["bajo"] * (n - n_ca)
    return pd.DataFrame({"id_zona": id_zona, "nivel": niveles, "fam": fam})


def test_zona_califica_5_inmuebles_o_20_por_ciento():
    pl = pd.concat([
        _zona("A", 100, 5),                    # exactamente 5 (5 %) -> califica
        _zona("B", 100, 4),                    # 4 y 4 % -> no
        _zona("C", 20, 4),                     # 4/20 = 20 % exacto -> califica
        _zona("D", 21, 4),                     # 4/21 = 19,05 % -> no
        _zona("E", 10, 5, fam="otra"),         # concentración pero sin familia con obra -> no
        _zona("F", 10, 0),                     # sin críticos ni altos -> no
    ], ignore_index=True)
    ok = p.zonas_que_califican(pl)
    assert ok.to_dict() == {"A": True, "B": False, "C": True, "D": False, "E": False, "F": False}


def test_zona_cuenta_criticos_y_altos():
    pl = pd.DataFrame({"id_zona": ["A"] * 5, "nivel": ["crítico", "crítico", "alto", "alto", "alto"],
                       "fam": "incendio_forestal"})
    assert bool(p.zonas_que_califican(pl)["A"])


# ---------------------------------------------------------------------------------------------
# Efectos
# ---------------------------------------------------------------------------------------------
def _pl_efectos():
    """Cada fila: amenaza 1, vf 0.8, vs 0.5, E 1, w1=w2=0.5 -> puntaje original 100*1*(0.5*0.8+0.5*0.5)*1 = 65."""
    filas = [
        # id, zona, estado, material, t_est, t_mat
        ("a", "Z1", "bueno", "concreto", 0.0, 0.0),
        ("b", "Z1", "malo", "bahareque", 1.0, 0.7),
        ("c", "Z1", "malo", "bahareque", 1.0, 0.7),
        ("d", "Z2", "malo", "bahareque", 1.0, 0.7),
        ("e", "Z2", "bueno", "concreto", 0.0, 0.0),
        ("f", "Z3", "bueno", "concreto", 0.0, 0.0),
    ]
    pl = pd.DataFrame(filas, columns=["id", "id_zona", "estado_estructural", "material_predominante", "t_est", "t_mat"])
    pl = pl.set_index("id")
    pl["fam"] = pl["id_zona"].map({"Z1": "deslizamiento", "Z2": "deslizamiento", "Z3": "incendio_forestal"})
    pl["amenaza"], pl["vf"], pl["vs"], pl["exposicion"] = 1.0, 0.8, 0.5, 1.0
    pl["puntaje"], pl["nivel"] = 65.0, "crítico"
    return pl


def test_efectos_de_cada_medida():
    pl = _pl_efectos()
    regla = pd.Series({"a": "R2", "b": "R2", "c": "R1", "d": "R2b", "e": "R4", "f": "R2"})
    califica = pd.Series({"Z1": True, "Z2": False, "Z3": True})
    ef = p.aplicar_efectos(pl, regla, califica, W1, W2, UMBRALES)
    # a) R2 sin mejoramiento (bueno, concreto): amenaza x0.6 -> 100*0.6*(0.4+0.25)*1 = 39 -> alto (35 <= 39 < 50)
    assert ef.loc["a", "puntaje_despues"] == pytest.approx(39.0)
    assert ef.loc["a", "nivel_despues"] == "alto" and not ef.loc["a", "mejora"]
    # b) R2 con mejoramiento: vf = 0.8 - (0.25*1 + 0.25*0.7) = 0.375 (estado bueno, concreto);
    #    100*0.6*(0.5*0.375 + 0.5*0.5) = 60*0.4375 = 26.25 -> medio
    assert ef.loc["b", "puntaje_despues"] == pytest.approx(26.25)
    assert ef.loc["b", "nivel_despues"] == "medio" and ef.loc["b", "mejora"]
    # c) R1 reubicar: E = 0 -> puntaje 0 -> bajo
    assert ef.loc["c", "puntaje_despues"] == pytest.approx(0.0)
    assert ef.loc["c", "nivel_despues"] == "bajo" and ef.loc["c", "reubica"]
    # d) R2b (zona sin obra, factor 1) solo mejoramiento: 100*1*0.4375 = 43.75 -> alto
    assert ef.loc["d", "puntaje_despues"] == pytest.approx(43.75)
    assert ef.loc["d", "nivel_despues"] == "alto"
    # e) R4 en zona sin obra: sin efecto -> conserva puntaje 65 y nivel crítico originales
    assert ef.loc["e", "puntaje_despues"] == 65.0 and ef.loc["e", "nivel_despues"] == "crítico"
    # f) cortafuego (incendio) x0.5 -> 100*0.5*0.65 = 32.5 -> medio
    assert ef.loc["f", "puntaje_despues"] == pytest.approx(32.5)
    assert ef.loc["f", "nivel_despues"] == "medio"
    assert ef.loc["a", "factor_obra"] == 0.6 and ef.loc["f", "factor_obra"] == 0.5 and ef.loc["d", "factor_obra"] == 1.0


def test_la_obra_tambien_afecta_a_los_de_r4_de_la_zona():
    pl = _pl_efectos().loc[["a"]]
    ef = p.aplicar_efectos(pl, pd.Series({"a": "R4"}), pd.Series({"Z1": True}), W1, W2, UMBRALES)
    assert ef.loc["a", "puntaje_despues"] == pytest.approx(39.0)   # 100*0.6*0.65, sin mejoramiento


# ---------------------------------------------------------------------------------------------
# Prioridad de zona
# ---------------------------------------------------------------------------------------------
def test_prioridad_de_zona_dos_zonas():
    pl = pd.DataFrame([
        # id_zona, nivel, puntaje, num_personas, vulnerables, n_eventos_zona
        ("Z1", "crítico", 60.0, 4, 2, 2),   # 60 * (1 + 2/4) = 90
        ("Z1", "alto", 40.0, 2, 0, 2),      # 40 * 1 = 40
        ("Z1", "medio", 25.0, 3, 3, 2),     # no es crítico ni alto: no suma
        ("Z2", "crítico", 55.0, 5, 5, 4),   # 55 * (1 + 5/5) = 110
        ("Z2", "alto", 38.0, 0, 0, 4),      # personas 0: peso 1 sin dividir por cero -> 38
    ], columns=["id_zona", "nivel", "puntaje", "num_personas", "vulnerables", "n_eventos_zona"])
    pr = p.prioridad_zona(pl)
    # eventos normalizados: Z1 2/4 = 0.5, Z2 4/4 = 1.0 -> + 10 * norm
    # Z1 = 90 + 40 + 5 = 135 ; Z2 = 110 + 38 + 10 = 158
    assert pr["Z1"] == pytest.approx(135.0)
    assert pr["Z2"] == pytest.approx(158.0)
    assert pr.sort_values(ascending=False).index.tolist() == ["Z2", "Z1"]


def test_prioridad_sin_eventos():
    pl = pd.DataFrame({"id_zona": ["Z1"], "nivel": ["crítico"], "puntaje": [50.0], "num_personas": [2],
                       "vulnerables": [0], "n_eventos_zona": [0]})
    assert p.prioridad_zona(pl)["Z1"] == pytest.approx(50.0)


# ---------------------------------------------------------------------------------------------
# Costos
# ---------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def costos():
    return p.costos_desde_csv()


def test_costos_unitarios_desde_costos_referencia(costos):
    cop = {k: v["cop"] for k, v in costos.items()}
    assert cop == {"reubicacion": 135e6, "mejoramiento": 28e6, "muro": 3.2e6, "drenaje": 650e3,
                   "canalizacion": 18e6, "limpieza_cauce": 120e3, "cortafuego": 4.5e6, "visita": 350e3}


def test_costo_de_obra_por_familia_de_amenaza(costos):
    # deslizamiento: frente = 1000 m * 0.5 = 500 m; muro 500*3,2M = 1.600M; drenaje 500*650k = 325M -> 1.925M
    r = p.costo_obra("deslizamiento", {"perimetro_m": 1000.0, "area_ha": 20.0, "cauce_m": None}, costos)
    assert r["cantidad"] == pytest.approx(500.0)
    assert r["costo"] == pytest.approx(1_925_000_000)
    # inundación con 400 m de cauce: canalización 400*18M = 7.200M; limpieza 400*1 año*120k = 48M -> 7.248M
    r = p.costo_obra("inundacion", {"perimetro_m": 1000.0, "area_ha": 20.0, "cauce_m": 400.0}, costos)
    assert r["costo"] == pytest.approx(7_248_000_000) and r["unidad"] == "m de cauce"
    # inundación sin cauce mapeado: 1000*0.5 = 500 m -> 500*18M + 500*120k = 9.000M + 60M = 9.060M
    r = p.costo_obra("inundacion", {"perimetro_m": 1000.0, "area_ha": 20.0, "cauce_m": None}, costos)
    assert r["costo"] == pytest.approx(9_060_000_000)
    # incendio: 10 % de 50 ha = 5 ha * 4,5M = 22,5M
    r = p.costo_obra("incendio_forestal", {"perimetro_m": 1.0, "area_ha": 50.0, "cauce_m": None}, costos)
    assert r["costo"] == pytest.approx(22_500_000) and r["cantidad"] == pytest.approx(5.0)
    # familia sin obra o sin geometría -> sin costo
    assert p.costo_obra("otra", {"perimetro_m": 1.0, "area_ha": 1.0, "cauce_m": None}, costos)["costo"] == 0.0
    assert p.costo_obra("deslizamiento", None, costos)["costo"] == 0.0


# ---------------------------------------------------------------------------------------------
# Plan completo sobre datos sintéticos (2 zonas)
# ---------------------------------------------------------------------------------------------
def plan_sintetico() -> pd.DataFrame:
    """ZD (deslizamiento, califica) y ZV (inundación, no califica). w1 = w2 = 0.5, vs = 0.5, E = 1."""
    # id, zona, fam, nivel, puntaje, amenaza, nivel_amenaza, estado, material, t_est, t_mat, personas, pend
    f = [
        ("D1", "ZD", "deslizamiento", "crítico", 65.0, 1.0, "alta", "malo", "concreto", 1.0, 0.0, 4, 50.0),
        ("D2", "ZD", "deslizamiento", "crítico", 52.0, 0.8, "media", "bueno", "concreto", 0.0, 0.0, 3, 10.0),
        ("D3", "ZD", "deslizamiento", "alto", 39.0, 0.6, "media", "bueno", "concreto", 0.0, 0.0, 2, 10.0),
        ("D4", "ZD", "deslizamiento", "alto", 39.0, 0.6, "media", "malo", "bahareque", 1.0, 0.7, 1, 10.0),
        ("D5", "ZD", "deslizamiento", "medio", 26.0, 0.4, "baja", "bueno", "concreto", 0.0, 0.0, 2, 10.0),
        ("V1", "ZV", "inundacion", "crítico", 55.0, 1.0, "media", "bueno", "concreto", 0.0, 0.0, 2, 10.0),
        ("V2", "ZV", "inundacion", "medio", 25.0, 0.5, "media", "bueno", "concreto", 0.0, 0.0, 1, 10.0),
        ("V3", "ZV", "inundacion", "bajo", 10.0, 0.5, "media", "bueno", "concreto", 0.0, 0.0, 1, 10.0),
        ("V4", "ZV", "inundacion", "bajo", 10.0, 0.5, "media", "bueno", "concreto", 0.0, 0.0, 1, 10.0),
        ("V5", "ZV", "inundacion", "bajo", 10.0, 0.5, "media", "bueno", "concreto", 0.0, 0.0, 1, 10.0),
        ("V6", "ZV", "inundacion", "bajo", 10.0, 0.5, "media", "bueno", "concreto", 0.0, 0.0, 1, 10.0),
    ]
    cols = ["id_inmueble", "id_zona", "fam", "nivel", "puntaje", "amenaza", "nivel_amenaza", "estado_estructural",
            "material_predominante", "t_est", "t_mat", "num_personas", "pendiente"]
    df = pd.DataFrame(f, columns=cols)
    df["vf"], df["vs"], df["exposicion"] = 0.8, 0.5, 1.0
    df["n_eventos_zona"] = df["id_zona"].map({"ZD": 3, "ZV": 6})
    df.attrs["meta"] = {"w1_usado": W1, "w2_usado": W2, "umbrales_nivel": UMBRALES}
    inm = pd.DataFrame({"pendiente_terreno_pct": df["pendiente"].to_numpy(), "distancia_cauce_m": 500.0,
                        "construccion_nueva": False, "sin_visita": False, "dato_imputado": False},
                       index=df["id_inmueble"])
    inm.loc["V1", "dato_imputado"] = True
    inm.loc["V2", "sin_visita"] = True
    hog = pd.DataFrame([
        ("D1", 1, 1, 0, 4),   # vulnerables 2 (<= 4 personas)
        ("D2", 3, 1, 0, 3),   # 3 + 1 = 4, tope a las 3 personas del hogar -> 3
        ("D4", 0, 1, 0, 1),   # 1
    ], columns=["id_inmueble", "menores_5", "adultos_mayores", "personas_discapacidad", "num_personas"])
    geos = {"ZD": {"perimetro_m": 1000.0, "area_ha": 20.0, "cauce_m": None},
            "ZV": {"perimetro_m": 800.0, "area_ha": 10.0, "cauce_m": 300.0}}
    return p.calcular_desde_datos(df, inm, hog, geos, p.costos_desde_csv())


@pytest.fixture(scope="module")
def plan():
    return plan_sintetico()


def _fila(plan, zona, medida):
    r = plan[(plan["id_zona"] == zona) & (plan["medida"] == medida)]
    assert len(r) == 1, (zona, medida, plan[["id_zona", "medida"]].to_dict("records"))
    return r.iloc[0]


def test_plan_reglas_y_orden(plan):
    # ZD: D1 R1; D2, D3, D4 R2 (4 de 5 críticos/altos); D5 R4. ZV: V1, V2 R3; V3-V6 R4.
    # Prioridad ZD = (65*1.5 + 52*2 + 39*1 + 39*2) + 10*(3/6) = 318.5 + 5 = 323.5 ; ZV = 55 + 10 = 65
    assert plan[["id_zona", "medida"]].to_records(index=False).tolist() == [
        ("ZD", "Reubicar"), ("ZD", "Mitigar"), ("ZD", "Comunicar a las familias"),
        ("ZV", "Vigilar y controlar la ocupación"), ("ZV", "Comunicar a las familias")]
    assert plan["orden"].tolist() == [1, 2, 3, 4, 5]
    assert _fila(plan, "ZD", "Reubicar")["prioridad_zona"] == pytest.approx(323.5)
    assert _fila(plan, "ZV", "Comunicar a las familias")["prioridad_zona"] == pytest.approx(65.0)
    assert _fila(plan, "ZD", "Mitigar")["reglas_ids"] == "R2"


def test_plan_meta_de_reduccion_y_proteccion(plan):
    t = plan.attrs["resumen"]["totales"]
    # críticos antes: D1, D2, V1 = 3; después: V1 se queda (sin efecto) = 1 -> 100*(3-1)/3 = 66.7 %
    assert (t["criticos_antes"], t["criticos_despues"], t["reduccion_pct"]) == (3, 1, 66.7)
    # D1 (R1): 0 bajo; D2: 100*0.36*... = 31.2 medio (100*0.6*0.8*0.65); D3: 23.4 medio; D4 con mejoramiento:
    # 100*0.36*0.4375 = 15.75 bajo; D5 (R4, obra): 100*0.6*0.4*0.65 = 15.6 bajo (baja de nivel, no protegido).
    assert t["inmuebles_bajan_de_nivel"] == 5
    # protegidos (salen de crítico/alto): D1 4 + D2 3 + D3 2 + D4 1 = 10 personas
    assert t["personas_protegidas"] == 10
    # vulnerables protegidos: D1 2 + D2 min(4, 3)=3 + D3 0 + D4 1 = 6
    assert t["vulnerables_protegidos"] == 6
    zd = _fila(plan, "ZD", "Mitigar")
    assert (zd["criticos_antes"], zd["criticos_despues"]) == (1, 0)
    assert (zd["personas"], zd["personas_vulnerables"], zd["personas_protegidas"]) == (6, 4, 6)
    assert _fila(plan, "ZD", "Reubicar")["vulnerables_protegidos"] == 2
    v1 = _fila(plan, "ZV", "Vigilar y controlar la ocupación")
    assert (v1["criticos_antes"], v1["criticos_despues"], v1["personas_protegidas"]) == (1, 1, 0)
    ind = plan.attrs["resumen"]["indicadores_vulnerables"]
    # críticos y altos: D1..D4 y V1 -> personas 4+3+2+1+2 = 12; vulnerables 2+3+0+1+0 = 6, todos protegidos
    assert ind["personas_en_riesgo_critico_alto"] == 12
    assert (ind["vulnerables_en_riesgo_critico_alto"], ind["vulnerables_sin_proteger"]) == (6, 0)


def test_plan_costos(plan):
    # Reubicar ZD: 1 vivienda * 135M
    assert _fila(plan, "ZD", "Reubicar")["costo_estimado"] == 135_000_000
    # Mitigar ZD: obra 1.925M + 1 mejoramiento (D4) 28M = 1.953M
    m = _fila(plan, "ZD", "Mitigar")
    assert (m["costo_obra"], m["costo_mejoramiento"], m["costo_estimado"]) == (1_925_000_000, 28_000_000, 1_953_000_000)
    assert _fila(plan, "ZD", "Comunicar a las familias")["costo_estimado"] == 0
    # Vigilar ZV: 2 visitas * 350k = 700k (la zona no tiene R2: sin obra)
    v = _fila(plan, "ZV", "Vigilar y controlar la ocupación")
    assert (v["costo_visitas"], v["costo_obra"], v["costo_estimado"]) == (700_000, 0, 700_000)
    r = plan.attrs["resumen"]
    # total = 135M + 1.953M + 700k = 2.088.700.000 ; por persona protegida = 2.088.700.000 / 10 = 208.870.000
    assert r["totales"]["costo_total"] == 2_088_700_000
    assert r["totales"]["costo_por_persona_protegida"] == 208_870_000
    zd = next(z for z in r["zonas"] if z["id_zona"] == "ZD")
    # ZD: (135M + 1.953M) / 10 personas = 208.800.000
    assert zd["costo"] == 2_088_000_000 and zd["costo_por_persona_protegida"] == 208_800_000
    zv = next(z for z in r["zonas"] if z["id_zona"] == "ZV")
    assert zv["costo_por_persona_protegida"] is None and not zv["zona_con_obra"]


def test_plan_comparacion_mitigar_vs_reubicar(plan):
    mvr = plan.attrs["resumen"]["costos"]["mitigar_vs_reubicar"]
    assert [x["id_zona"] for x in mvr] == ["ZD"]          # ZV no tiene R1 ni R2
    z = mvr[0]
    assert (z["inmuebles_reubicar"], z["costo_reubicar"]) == (1, 135_000_000)
    # mitigar: 3 inmuebles R2; obra 1.925M + mejoramiento 28M = 1.953M -> 651M por inmueble
    assert (z["inmuebles_mitigar"], z["costo_mitigar"], z["costo_por_inmueble_mitigar"]) == (3, 1_953_000_000, 651_000_000)
    # reubicar lo mitigado costaría 3 * 135M = 405M
    assert z["costo_si_se_reubicara_lo_mitigado"] == 405_000_000


def test_plan_seguimiento_inicial(plan):
    s = plan.attrs["seguimiento_inicial"]
    assert s["D1"] == "pendiente de concepto técnico"
    assert {v for k, v in s.items() if k != "D1"} == {"identificado"}
    assert len(s) == 11


def test_resumen_justificacion_y_poblacion_por_zona(plan):
    r = plan.attrs["resumen"]
    assert r["version"] == p.VERSION_RESUMEN
    for z in r["zonas"]:
        j, pob = z["justificacion"], z["poblacion"]
        assert j["prioridad"] == pytest.approx(z["prioridad"])
        assert j["riesgo_ponderado"] + j["aporte_eventos"] == pytest.approx(j["prioridad"], abs=0.02)
        assert sum(j["por_nivel"].values()) == z["inmuebles"]
        assert j["zonas_total"] == len(r["zonas"])
        assert pob["personas_critico_alto"] <= pob["personas"]
        assert pob["personas_protegidas"] == z["personas_protegidas"]
        assert pob["vulnerables_critico_alto"] >= 0
