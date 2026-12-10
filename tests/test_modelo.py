"""Modelo de riesgo F1 (pipeline/modelo.py): funciones puras con valores calculados a mano.

Sin base de datos: todo se ejecuta sobre DataFrames sintéticos. Riesgo = A x (w1.VF + w2.VS) x E.
"""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import pytest

from pipeline import modelo as m


# ---------------------------------------------------------------------------------------------
# Amenaza
# ---------------------------------------------------------------------------------------------
def test_a0_por_nivel_y_valor_por_defecto():
    a0, bandera = m.amenaza_sitio(pd.Series(["baja", "Media", "ALTA", None, "otro"]))
    # baja 25, media 60, alta 100; faltante o desconocido -> media 60 con bandera
    assert a0.tolist() == [25.0, 60.0, 100.0, 60.0, 60.0]
    assert bandera.tolist() == [False, False, False, True, True]


def _zonas(**familias):
    return pd.DataFrame({"familia": list(familias.values())}, index=list(familias.keys()))


def _eventos(filas):
    return pd.DataFrame(filas, columns=["id_zona", "tipo_evento"])


def test_frecuencia_minmax_por_familia_y_caso_todos_iguales():
    zonas = _zonas(Z1="inundacion", Z2="inundacion", Z3="inundacion", Z4="deslizamiento")
    ev = _eventos([("Z1", "Inundación")] * 4 + [("Z2", "Encharcamiento")] * 2
                  + [("Z2", "Deslizamiento")]  # otra familia: no cuenta en Z2
                  + [("Z4", "Caída de muro")] * 3)
    F = m.frecuencia_zona(ev, zonas, anios=2)
    # Fz = N/T con T=2: Z1 4/2=2, Z2 2/2=1 (el deslizamiento se ignora), Z3 0.
    # min-max entre zonas de inundación: Z1 100*(2-0)/(2-0)=100, Z2 100*(1-0)/2=50, Z3 0.
    assert F["Z1"] == pytest.approx(100.0)
    assert F["Z2"] == pytest.approx(50.0)
    assert F["Z3"] == pytest.approx(0.0)
    # Z4 es la única zona de deslizamiento: max == min -> 50 (convención documentada)
    assert F["Z4"] == pytest.approx(50.0)


def test_frecuencia_todas_iguales_vale_50():
    zonas = _zonas(Z1="inundacion", Z2="inundacion")
    ev = _eventos([("Z1", "Inundación"), ("Z2", "Inundación")])
    assert m.frecuencia_zona(ev, zonas, anios=5).tolist() == [50.0, 50.0]
    # sin ningún evento tampoco hay variación
    assert m.frecuencia_zona(_eventos([]), zonas, anios=5).tolist() == [50.0, 50.0]


def test_impacto_media_y_maximo_acotado_y_zona_sin_eventos():
    zonas = _zonas(Z1="inundacion", Z2="inundacion", Z3="inundacion")
    ev = pd.DataFrame([
        # Z1: viviendas=10, personas=40
        # e1: (2/10 + 0/10 + 8/40 + 0/40)/4 = (0.2+0+0.2+0)/4 = 0.10 -> 10
        ("Z1", "Inundación", 2, 0, 8, 0),
        # e2: (5/10 + 1/10 + 20/40 + 4/40)/4 = (0.5+0.1+0.5+0.1)/4 = 0.30 -> 30
        ("Z1", "Inundación", 5, 1, 20, 4),
        # Z3: viviendas afectadas 20 > 10 -> proporción acotada a 1: (1+0+0+0)/4 = 0.25 -> 25
        ("Z3", "Encharcamiento", 20, 0, None, 0),
        # evento de otra familia en Z2: no cuenta -> Z2 sin eventos
        ("Z2", "Deslizamiento", 9, 9, 9, 9),
    ], columns=["id_zona", "tipo_evento", "viviendas_afectadas", "viviendas_destruidas",
                "personas_afectadas", "personas_heridas"])
    viv = pd.Series({"Z1": 10, "Z2": 10, "Z3": 10})
    per = pd.Series({"Z1": 40, "Z2": 40, "Z3": 40})
    I, sin_ev = m.impacto_zona(ev, zonas, viv, per)
    # Z1: 0.5*media(10,30) + 0.5*max(10,30) = 0.5*20 + 0.5*30 = 25
    assert I["Z1"] == pytest.approx(25.0)
    # Z3: un solo evento de 25 -> 0.5*25 + 0.5*25 = 25
    assert I["Z3"] == pytest.approx(25.0)
    assert I["Z2"] == 0.0 and bool(sin_ev["Z2"]) and not sin_ev["Z1"]


def test_amenaza_compuesta_formula():
    # A = 0.40*A0 + 0.30*F + 0.30*I con A0=60, F=100, I=25 -> (24 + 30 + 7.5)/100 = 0.615
    a = (m.W_AMENAZA["a0"] * 60 + m.W_AMENAZA["f"] * 100 + m.W_AMENAZA["i"] * 25) / 100
    assert a == pytest.approx(0.615)


# ---------------------------------------------------------------------------------------------
# Vulnerabilidad social
# ---------------------------------------------------------------------------------------------
def _hogar(n, men=0, adu=0, dis=0, sis="Sin encuesta", ten=None, inm="I1"):
    return {"id_inmueble": inm, "num_personas": n, "menores_5": men, "adultos_mayores": adu,
            "personas_discapacidad": dis, "grupo_sisben": sis, "tenencia": ten}


def _vsh(*filas):
    return m.vuln_social_hogar(pd.DataFrame(list(filas)))["vs_h"].tolist()


def test_reclasificacion_demografica_en_los_limites():
    c = m._clase_proporcion
    # 0 %->1, (0,5 %]->2, (5,10 %]->3, (10,20 %]->4, >20 %->5; los límites caen en la clase inferior
    assert c(pd.Series([0.0, 0.0001, 0.05, 0.0501, 0.10, 0.1001, 0.20, 0.2001, 1.0])).tolist() == \
        [1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert c(pd.Series([np.nan])).isna().all()


def test_demografia_en_hogar_exactamente_5_10_20_por_ciento():
    # 20 personas: 1 menor (5 % ->2), 2 adultos mayores (10 % ->3), 4 con discapacidad (20 % ->4)
    # D = (2+3+4)/3 = 3 ; sin SISBEN ni tenencia se renormaliza todo el peso a D
    # VS = (3-1)/4 = 0.5
    assert _vsh(_hogar(20, 1, 2, 4)) == [pytest.approx(0.5)]
    # 100 personas: 6 % ->3, 11 % ->4, 21 % ->5 ; D=4 ; VS=(4-1)/4=0.75
    assert _vsh(_hogar(100, 6, 11, 21)) == [pytest.approx(0.75)]
    # 0 % en todo: D=1 -> 0
    assert _vsh(_hogar(10)) == [pytest.approx(0.0)]


def test_sisben_A5_B4_C3_D1_con_renormalizacion():
    # D=1 (aporta 0); solo SISBEN además -> pesos 0.50 y 0.35 se renormalizan a 0.35/0.85
    base = 0.35 / 0.85
    # A=5 -> (5-1)/4 = 1.00 ; B=4 -> 0.75 ; C=3 -> 0.50 ; D=1 -> 0
    esperado = [base * 1.00, base * 0.75, base * 0.50, 0.0]
    obtenido = _vsh(*[_hogar(10, sis=g) for g in ("A", "B", "C", "D")])
    assert obtenido == [pytest.approx(v) for v in esperado]
    # ("Sin encuesta" se omite: ya cubierto en los otros tests, VS solo demográfica)


def test_tenencia_mapa_y_renormalizacion():
    # D=1 y SISBEN "sin encuesta" -> pesos 0.50 y 0.15 -> 0.15/0.65 sobre (T-1)/4
    base = 0.15 / 0.65
    casos = {"Propia": 1, "Arrendada": 3, "Familiar": 3, "Cedida": 3, "Posesión sin título": 5}
    for texto, clase in casos.items():
        v = _vsh(_hogar(10, ten=texto))[0]
        assert v == pytest.approx(base * (clase - 1) / 4), texto


def test_sin_ningun_indicador_vs_desconocido():
    v = _vsh(_hogar(np.nan, sis="Sin encuesta", ten=None))
    assert np.isnan(v[0])


def test_vs_hogar_completo_pesos_50_35_15():
    # 3 personas, 1 menor (33 % ->5), 0, 0 -> D=(5+1+1)/3=7/3 ; SISBEN A=5 ; posesión sin título=5
    # VS = 0.50*(7/3-1)/4 + 0.35*(5-1)/4 + 0.15*(5-1)/4 = 0.50/3 + 0.35 + 0.15 = 2/3
    assert _vsh(_hogar(3, men=1, sis="A", ten="Posesión sin título")) == [pytest.approx(2 / 3)]


def test_vs_inmueble_ponderado_por_personas_y_sin_hogares():
    h = m.vuln_social_hogar(pd.DataFrame([
        _hogar(3, men=1, sis="A", ten="Posesión sin título", inm="I1"),   # VS=2/3, 3 personas
        _hogar(1, sis="D", ten="Propia", inm="I1"),                       # VS=0,   1 persona
    ]))
    res = m.vuln_social_inmueble(h, pd.Index(["I1", "I2"]))
    # I1 = (3*2/3 + 1*0)/(3+1) = 2/4 = 0.5 ; escala 0..100 -> (VS-1)/4*100 ya incluida en 0..1
    assert res.loc["I1", "vs"] == pytest.approx(0.5)
    assert not res.loc["I1", "sin_vs"]
    # I2 no tiene hogares: VS=0 con bandera
    assert res.loc["I2", "vs"] == 0.0 and bool(res.loc["I2", "sin_vs"])


def test_escala_vs_1_a_5_se_lleva_a_0_100():
    # (VS-1)/4*100: 1->0, 3->50, 5->100 (clase 5 en las tres demográficas, SISBEN A, posesión => 1.0)
    assert _vsh(_hogar(10, 10, 10, 10, sis="A", ten="Posesión sin título")) == [pytest.approx(1.0)]
    assert 100 * _vsh(_hogar(10, 10, 10, 10, sis="A", ten="Posesión sin título"))[0] == pytest.approx(100.0)
    # D=3 (VS=3) con solo la demográfica: (3-1)/4*100 = 50
    assert 100 * _vsh(_hogar(20, 1, 2, 4))[0] == pytest.approx(50.0)


# ---------------------------------------------------------------------------------------------
# Vulnerabilidad física y exposición
# ---------------------------------------------------------------------------------------------
def _inm_fisico(**kw):
    base = {"material_predominante": "concreto", "estado_estructural": "bueno", "tipo_ocupacion": "formal",
            "tipo_amenaza": "incendio_forestal", "tiene_alcantarillado": True, "tiene_muro_contencion": True,
            "eventos_previos": 0, "construccion_nueva": False, "sin_visita": False}
    return {**base, **kw}


def test_vf_categorias_de_material_estado_y_ocupacion():
    materiales = {"Concreto": 0.0, "Mixto": 0.5, "Bahareque": 0.7, "Madera": 0.8, "Materiales recuperados": 1.0}
    df = pd.DataFrame([_inm_fisico(material_predominante=k) for k in materiales])
    assert m.vuln_fisica(df)["mat"].tolist() == list(materiales.values())
    estados = {"Bueno": 0.0, "Regular": 0.5, "Malo": 1.0}
    df = pd.DataFrame([_inm_fisico(estado_estructural=k) for k in estados])
    assert m.vuln_fisica(df)["est"].tolist() == list(estados.values())
    # informal / invasión = 1 ; formal = 0 ; vacío = 0.5 con bandera de categoría desconocida
    df = pd.DataFrame([_inm_fisico(tipo_ocupacion=k) for k in ("Informal", "Invasión", "Formal", "")])
    t = m.vuln_fisica(df)
    assert t["ocu"].tolist() == [1.0, 1.0, 0.0, 0.5]
    assert t["cat_desconocida"].tolist() == [False, False, False, True]


def test_vf_material_desconocido_usa_bahareque_con_bandera():
    t = m.vuln_fisica(pd.DataFrame([_inm_fisico(material_predominante="adobe")]))
    assert t["mat"].iloc[0] == 0.7 and bool(t["cat_desconocida"].iloc[0])


def test_vf_eventos_previos_tope_4_y_construccion_nueva():
    df = pd.DataFrame([_inm_fisico(eventos_previos=e) for e in (0, 2, 4, 9)]
                      + [_inm_fisico(construccion_nueva=True, sin_visita=True),
                         _inm_fisico(construccion_nueva=True, sin_visita=False),
                         _inm_fisico(construccion_nueva=False, sin_visita=True)])
    t = m.vuln_fisica(df)
    # min(e,4)/4: 0, 0.5, 1, 1 (tope en 4 eventos)
    assert t["ev"].tolist()[:4] == [0.0, 0.5, 1.0, 1.0]
    # solo cuenta si es nueva Y sin visita
    assert t["nueva"].tolist()[4:] == [1.0, 0.0, 0.0]


def test_vf_proteccion_por_tipo_de_amenaza():
    df = pd.DataFrame([
        _inm_fisico(tipo_amenaza="Inundación", tiene_alcantarillado=False),
        _inm_fisico(tipo_amenaza="Inundación", tiene_alcantarillado=True),
        _inm_fisico(tipo_amenaza="Inundación", tiene_alcantarillado=None),
        _inm_fisico(tipo_amenaza="Deslizamiento", tiene_muro_contencion=False),
        _inm_fisico(tipo_amenaza="Deslizamiento", tiene_muro_contencion=True),
        _inm_fisico(tipo_amenaza="Incendio forestal", tiene_alcantarillado=False, tiene_muro_contencion=False),
    ])
    # sin alcantarillado -> 1 ; con -> 0 ; sin dato -> 0.5 ; muro análogo ; incendio -> siempre 0
    assert m.vuln_fisica(df)["prot"].tolist() == [1.0, 0.0, 0.5, 1.0, 0.0, 0.0]


def test_vf_total_y_sin_eventos():
    # máximo: material recuperado 1, malo 1, informal 1, 4+ eventos 1, sin alcantarillado 1, nueva sin visita 1
    #   VF = 0.25+0.25+0.15+0.15+0.10+0.10 = 1.0 ; VF' (sin eventos) = 0.85/0.85 = 1.0
    mx = _inm_fisico(material_predominante="Materiales recuperados", estado_estructural="Malo",
                     tipo_ocupacion="Informal", eventos_previos=7, tipo_amenaza="Inundación",
                     tiene_alcantarillado=False, construccion_nueva=True, sin_visita=True)
    # mínimo: todo 0 -> 0
    mn = _inm_fisico()
    # intermedio (caso inundación de verificación): bahareque .7, malo 1, informal 1, 2 eventos .5, sin alcantarillado 1
    #   VF  = .25*.7 + .25*1 + .15*1 + .15*.5 + .10*1 + 0 = .175+.25+.15+.075+.10 = 0.75
    #   VF' = (.175+.25+.15+.10)/0.85 = 0.675/0.85
    md = _inm_fisico(material_predominante="Bahareque", estado_estructural="Malo", tipo_ocupacion="Informal",
                     eventos_previos=2, tipo_amenaza="Inundación", tiene_alcantarillado=False)
    t = m.vuln_fisica(pd.DataFrame([mx, mn, md]))
    assert t["vf"].tolist() == [pytest.approx(1.0), pytest.approx(0.0), pytest.approx(0.75)]
    assert t["vf_sin_eventos"].tolist() == [pytest.approx(1.0), pytest.approx(0.0), pytest.approx(0.675 / 0.85)]


def test_exposicion_formula_tope_y_sin_personas():
    personas = pd.Series([0, 0, 0, 0, 1, 4, 8, 12, np.nan])
    uso = pd.Series(["residencial", "comercial", "Mixto", "Institucional", "residencial", "residencial",
                     "comercial", "residencial", "residencial"])
    e = m.exposicion(personas, uso)
    # sin personas: residencial 0 ; comercial, mixto, institucional 0.2
    assert e.tolist()[:4] == [0.0, 0.2, 0.2, 0.2]
    # 1 persona: 0.4 + 0.6*1/8 = 0.475 ; 4: 0.4+0.6*4/8 = 0.7 ; 8: 1.0 ; 12 -> tope 8 -> 1.0 ; NaN -> 0
    assert e.tolist()[4:] == [pytest.approx(0.475), pytest.approx(0.7), pytest.approx(1.0),
                              pytest.approx(1.0), 0.0]
    # sin columna de uso: 0 personas -> 0
    assert m.exposicion(pd.Series([0, 4])).tolist() == [0.0, pytest.approx(0.7)]


# ---------------------------------------------------------------------------------------------
# Puntaje: casos de verificación (uno por tipo de amenaza y uno sin personas)
# ---------------------------------------------------------------------------------------------
def _inmuebles_verificacion():
    filas = [
        # I1 inundación: A0 alta 100 ; zona sin eventos -> F=50, I=0 -> A=(40+15+0)/100=0.55
        dict(id_inmueble="I1", id_zona="ZI", tipo_amenaza="inundacion", nivel_amenaza="alta", uso="residencial",
             material_predominante="Bahareque", estado_estructural="Malo", tipo_ocupacion="Informal",
             eventos_previos=2, tiene_alcantarillado=False, tiene_muro_contencion=None,
             construccion_nueva=False, sin_visita=False, num_personas=4),
        # I2 deslizamiento: A0 media 60 -> A=(24+15)/100=0.39
        dict(id_inmueble="I2", id_zona="ZD", tipo_amenaza="deslizamiento", nivel_amenaza="media", uso="residencial",
             material_predominante="Concreto", estado_estructural="Bueno", tipo_ocupacion="Formal",
             eventos_previos=0, tiene_alcantarillado=None, tiene_muro_contencion=False,
             construccion_nueva=True, sin_visita=True, num_personas=2),
        # I3 incendio forestal: A0 baja 25 -> A=(10+15)/100=0.25
        dict(id_inmueble="I3", id_zona="ZF", tipo_amenaza="incendio_forestal", nivel_amenaza="baja", uso="residencial",
             material_predominante="Mixto", estado_estructural="Regular", tipo_ocupacion="Formal",
             eventos_previos=6, tiene_alcantarillado=None, tiene_muro_contencion=None,
             construccion_nueva=False, sin_visita=False, num_personas=10),
        # I4 sin personas, residencial: E=0 -> puntaje 0
        dict(id_inmueble="I4", id_zona="ZI", tipo_amenaza="inundacion", nivel_amenaza=None, uso="residencial",
             material_predominante="Madera", estado_estructural="Malo", tipo_ocupacion="Informal",
             eventos_previos=3, tiene_alcantarillado=False, tiene_muro_contencion=None,
             construccion_nueva=False, sin_visita=False, num_personas=0),
    ]
    inm = pd.DataFrame(filas).set_index("id_inmueble")
    hog = pd.DataFrame([
        _hogar(3, men=1, sis="A", ten="Posesión sin título", inm="I1"),   # VS 2/3
        _hogar(1, sis="D", ten="Propia", inm="I1"),                       # VS 0
        _hogar(2, adu=1, sis="B", ten="Arrendada", inm="I2"),
        _hogar(10, sis="Sin encuesta", ten="Cedida", inm="I3"),
    ])
    # un único evento de otra familia (deslizamiento en una zona de inundación): no cuenta para A
    # (F=50 y I=0 en todas las zonas) pero evita el caso de tabla de eventos vacía
    ev = pd.DataFrame([("ZI", "Deslizamiento", "2015-06-01", False, 1, 0, 1, 0)],
                      columns=["id_zona", "tipo_evento", "fecha", "fecha_futura", "viviendas_afectadas",
                               "viviendas_destruidas", "personas_afectadas", "personas_heridas"])
    zon = {"ZI": "inundacion", "ZD": "deslizamiento", "ZF": "incendio_forestal"}
    return inm, ev, zon, hog


def _calcular(params=None):
    inm, ev, zon, hog = _inmuebles_verificacion()
    p = {"pesos": {"w1": 0.6, "w2": 0.4}}
    p.update(params or {})
    return m.calcular_desde_datos(inm, ev, zon, hog, p, w_fijados=True, validar=False).set_index("id_inmueble")


def test_casos_de_verificacion_puntaje_a_mano():
    d = _calcular()
    # w1=0.6, w2=0.4 (fijados) ; F=50 e I=0 en las tres zonas (sin eventos)
    #
    # I1 inundación: A=0.55 ; VF=0.75 ; VS=(3*2/3+1*0)/4=0.5 ; E=0.4+0.6*4/8=0.7
    #   puntaje = 100*0.55*(0.6*0.75+0.4*0.5)*0.7 = 100*0.55*0.65*0.7 = 25.025
    # I2 deslizamiento: A=0.39 ; VF=0.10(sin muro)+0.10(nueva sin visita)=0.2 ;
    #   D: 0 menores ->1, 1/2=50 % ->5, 0 ->1 => 7/3 ; S=B=4 ; T=arrendada=3
    #   VS=0.5*(4/3)/4+0.35*3/4+0.15*2/4 = 0.1666667+0.2625+0.075 = 0.5041667 ; E=0.4+0.6*2/8=0.55
    #   puntaje = 100*0.39*(0.12+0.4*0.5041667)*0.55 = 100*0.39*0.3216667*0.55 = 6.89975
    # I3 incendio: A=0.25 ; VF=.25*.5+.25*.5+.15*1 = 0.4 (6 eventos -> tope 4 ; incendio sin protección) ;
    #   VS: D=1 (0), sin SISBEN, cedida T=3 -> (0.15/0.65)*0.5 = 0.1153846 ; E=1.0 (10 personas, tope 8)
    #   puntaje = 100*0.25*(0.6*0.4+0.4*0.1153846)*1 = 25*0.2861538 = 7.153846
    # I4 sin personas: E=0 -> 0
    assert d.loc["I1", "amenaza"] == pytest.approx(0.55, abs=1e-4)
    assert d.loc["I1", "vuln_fisica"] == pytest.approx(0.75, abs=1e-4)
    assert d.loc["I1", "vuln_social"] == pytest.approx(0.5, abs=1e-4)
    assert d.loc["I1", "exposicion"] == pytest.approx(0.7, abs=1e-4)
    assert d.loc["I1", "puntaje"] == pytest.approx(25.025, abs=0.006)
    assert d.loc["I2", "amenaza"] == pytest.approx(0.39, abs=1e-4)
    assert d.loc["I2", "vuln_fisica"] == pytest.approx(0.2, abs=1e-4)
    assert d.loc["I2", "vuln_social"] == pytest.approx(0.5041667, abs=1e-4)
    assert d.loc["I2", "exposicion"] == pytest.approx(0.55, abs=1e-4)
    assert d.loc["I2", "puntaje"] == pytest.approx(6.89975, abs=0.006)
    assert d.loc["I3", "amenaza"] == pytest.approx(0.25, abs=1e-4)
    assert d.loc["I3", "vuln_fisica"] == pytest.approx(0.4, abs=1e-4)
    assert d.loc["I3", "vuln_social"] == pytest.approx(0.1153846, abs=1e-4)
    assert d.loc["I3", "exposicion"] == pytest.approx(1.0, abs=1e-4)
    assert d.loc["I3", "puntaje"] == pytest.approx(7.153846, abs=0.006)
    assert d.loc["I4", "exposicion"] == 0.0 and d.loc["I4", "puntaje"] == 0.0
    assert d.loc["I4", "vuln_social"] == 0.0  # sin hogares: VS 0 (E ya anula el riesgo)
    # ranking: I1 > I3 > I2 > I4
    assert d["posicion"].sort_values().index.tolist() == ["I1", "I3", "I2", "I4"]


def test_puntaje_formula_directa():
    assert m.puntaje(0.55, 0.75, 0.5, 0.7, 0.6, 0.4) == pytest.approx(25.025)
    assert m.puntaje(0.55, 0.75, 0.5, 0.0, 0.6, 0.4) == 0.0


# ---------------------------------------------------------------------------------------------
# Umbrales y niveles
# ---------------------------------------------------------------------------------------------
def test_umbrales_calibrados_p50_p80_p95():
    # 0..100 (101 valores): cuantil q cae en la posición 100*q -> 50, 80, 95
    u = m.calibrar_umbrales(pd.Series(range(101), dtype=float))
    assert u == {"medio": 50.0, "alto": 80.0, "critico": 95.0}


def test_nivel_en_los_limites():
    casos = [(0, "bajo"), (19.99, "bajo"), (20, "medio"), (34.99, "medio"), (35, "alto"),
             (49.99, "alto"), (50, "crítico"), (100, "crítico")]
    for p, esperado in casos:
        assert m.nivel(p) == esperado, p
    u = {"medio": 7.0, "alto": 14.3, "critico": 22.3}
    assert [m.nivel(p, u) for p in (6.99, 7.0, 14.29, 14.3, 22.29, 22.3)] == \
        ["bajo", "medio", "medio", "alto", "alto", "crítico"]
    # un umbral parcial se combina con los de defecto
    assert m.nivel(30, {"critico": 30}) == "crítico" and m.nivel(25, {"critico": 30}) == "medio"


def test_nivel_componente_cinco_pasos():
    pasos = [(0, "muy baja"), (19.99, "muy baja"), (20, "baja"), (39.9, "baja"), (40, "media"),
             (60, "alta"), (79.9, "alta"), (80, "muy alta"), (100, "muy alta")]
    for v, esperado in pasos:
        assert m.nivel_componente(v) == esperado, v
    assert m.nivel_componente(None) is None and m.nivel_componente(float("nan")) is None


def test_umbrales_calibrados_en_el_pipeline_y_override_del_administrador():
    d = _calcular()
    meta = pd.DataFrame().attrs  # placeholder para claridad
    inm, ev, zon, hog = _inmuebles_verificacion()
    out = m.calcular_desde_datos(inm, ev, zon, hog, {"pesos": {"w1": 0.6, "w2": 0.4}}, True, validar=False)
    meta = out.attrs["meta"]
    # puntajes ordenados: 0, 6.89975, 7.153846, 25.025
    #   P50 = (6.89975+7.153846)/2 = 7.0268 -> 7.0
    #   P80 = 7.153846 + 0.4*(25.025-7.153846) = 14.3023 -> 14.3
    #   P95 = 7.153846 + 0.85*(25.025-7.153846) = 22.3443 -> 22.3
    assert meta["umbrales_nivel"] == {"medio": 7.0, "alto": 14.3, "critico": 22.3}
    assert meta["origen_umbrales"].startswith("calibrados")
    niv = out.set_index("id_inmueble")["nivel"]
    # I1 25.025>=22.3 crítico ; I3 7.15>=7.0 medio ; I2 6.9<7.0 bajo ; I4 0 bajo
    assert niv.to_dict() == {"I1": "crítico", "I2": "bajo", "I3": "medio", "I4": "bajo"}
    assert d.loc["I1", "nivel"] == "crítico"

    # umbrales explícitos del administrador mandan sobre la calibración
    fijos = {"medio": 1.0, "alto": 10.0, "critico": 20.0}
    out2 = m.calcular_desde_datos(inm, ev, zon, hog, {"pesos": {"w1": 0.6, "w2": 0.4}, "umbrales_nivel": fijos,
                                                      "_fijados": {"umbrales_nivel"}}, True, validar=False)
    assert out2.attrs["meta"]["umbrales_nivel"] == fijos
    assert out2.attrs["meta"]["origen_umbrales"] == "fijados por el administrador"
    assert out2.set_index("id_inmueble")["nivel"].to_dict() == \
        {"I1": "crítico", "I2": "medio", "I3": "medio", "I4": "bajo"}


# ---------------------------------------------------------------------------------------------
# Explicación (top_variables)
# ---------------------------------------------------------------------------------------------
PLANTILLAS = [
    r"amenaza del sitio (baja|media|alta|sin dato)", r"zona con \d+ eventos", r"afectación histórica en la zona",
    r"material [a-z ]+", r"estado estructural [a-z ]+", r"ocupación informal", r"\d+ eventos previos",
    r"sin alcantarillado", r"sin muro de contención", r"construcción nueva sin visita",
    r"alta proporción de población vulnerable", r"hogares con SISBÉN de menores ingresos",
    r"tenencia sin título o precaria", r"\d+ personas expuestas",
]


def test_top_variables_maximo_tres_textos_en_espanol_sin_datos_de_hogar():
    d = _calcular()
    for idx, fila in d.iterrows():
        tv = json.loads(fila["top_variables"])
        assert isinstance(tv, list) and len(tv) <= 3, idx
        assert all(isinstance(t, str) and t for t in tv), idx
        # solo plantillas fijas: nunca un valor identificador de hogar (SISBÉN/tenencia/ids/conteos de miembros)
        for t in tv:
            assert any(re.fullmatch(p, t) for p in PLANTILLAS), f"{idx}: texto fuera de plantilla {t!r}"
            assert idx not in t
    # con puntaje > 0 hay al menos una explicación; sin personas (E=0, puntaje 0) puede quedar vacía
    assert len(json.loads(d.loc["I1", "top_variables"])) == 3
    assert json.loads(d.loc["I4", "top_variables"]) == []


# ---------------------------------------------------------------------------------------------
# Estimación de w1 y w2
# ---------------------------------------------------------------------------------------------
def _rng_x(n=600, semilla=7):
    rng = np.random.default_rng(semilla)
    return rng.uniform(0.1, 1.0, n), rng.uniform(0.1, 1.0, n)


def test_estimacion_coeficientes_no_negativos_y_w1_en_0_1():
    x1, x2 = _rng_x()
    y = 4.0 * x1 + 2.0 * x2  # ajuste exacto: b=(4, 2) -> w1 = 4/6 = 0.667
    est = m.estimar_pesos(y, x1, x2, remuestreos=20)
    assert est["ok"] and est["beta1"] >= 0 and est["beta2"] >= 0
    assert 0.0 <= est["w1"] <= 1.0
    assert est["w1"] == pytest.approx(2 / 3, abs=0.03)
    assert est["w1"] == pytest.approx(est["beta1"] / (est["beta1"] + est["beta2"]))


def test_estimacion_x2_sin_efecto_y_piso_w2():
    x1, x2 = _rng_x(semilla=11)
    y = 5.0 * x1  # X2 no aporta: beta2 -> 0, w1 -> 1
    est = m.estimar_pesos(y, x1, x2, remuestreos=20)
    assert est["ok"] and est["beta2"] >= 0
    assert est["w1"] > 0.9, "el ajuste debería dejar casi todo el peso en X1"
    w1, w2, motivo = m.pesos_usados(est["w1"])
    # w2 estimado < 0.3 -> piso normativo (Ley 1523): se usan 0.7 / 0.3
    assert (w1, w2) == (pytest.approx(0.7), pytest.approx(0.3))
    assert w1 + w2 == pytest.approx(1.0) and "piso" in motivo


def test_pesos_usados_sin_piso_con_piso_y_admin():
    w1, w2, motivo = m.pesos_usados(0.6)
    assert (w1, w2) == (0.6, pytest.approx(0.4)) and "estimados" in motivo
    # w1=0.8 -> w2=0.2 < 0.3 -> (0.7, 0.3)
    assert m.pesos_usados(0.8)[:2] == (pytest.approx(0.7), 0.3)
    # los pesos fijados por el administrador mandan, incluso por debajo del piso
    assert m.pesos_usados(0.9, {"w1": 0.85, "w2": 0.15}) == (0.85, 0.15, "fijados por el administrador")


def test_estimacion_falla_vuelve_a_pesos_por_defecto():
    x1 = np.zeros(10)  # columna sin variación -> la ecuación no tiene solución
    est = m.estimar_pesos(np.ones(10), x1, np.linspace(0.1, 1, 10), remuestreos=5)
    assert est["ok"] is False and est["motivo"]
    assert est["w1"] == 0.6 and est["beta1"] is None and est["w1_ic95"] is None
    assert m.pesos_usados(est["w1"])[:2] == (0.6, pytest.approx(0.4))


def test_calculo_con_tabla_de_eventos_vacia():
    """Borde: sin ningún evento el modelo debe calcular igual (A solo con A0 y F=50, I=0)."""
    inm, ev, zon, hog = _inmuebles_verificacion()
    try:
        out = m.calcular_desde_datos(inm, ev.iloc[0:0], zon, hog, {"pesos": {"w1": 0.6, "w2": 0.4}}, True,
                                     validar=False)
    except ValueError as exc:  # BUG modelo.py: groupby("id_zona") ambiguo (índice y columna)
        pytest.fail(f"BUG en pipeline/modelo.py (frecuencia_zona/impacto_zona, groupby 'id_zona'): {exc}")
    assert len(out) == 4
