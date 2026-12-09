"""Pruebas de pipeline/limpieza.py (TC-001, NFR-002)."""
import re
import time
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Polygon

from pipeline import limpieza as lm

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
HOY = date(2026, 12, 9)


@pytest.fixture(scope="module")
def corrida(tmp_path_factory):
    base = tmp_path_factory.mktemp("salida")
    t0 = time.time()
    res = lm.main(RAW, base / "processed", base / "docs", fecha_referencia=HOY)
    res["segundos"] = time.time() - t0
    res["base"] = base
    return res


# ------------------------------------------------------------ integracion
def test_filas_leidas_por_archivo():
    datos, ent = lm.cargar(RAW)
    f = ent["filas"]
    assert f["inmuebles.csv"] == 915
    assert f["hogares.csv"] == 1220
    assert f["zonas_amenaza.geojson"] == 35
    assert f["eventos_historicos.csv"] == 140


def test_duplicados(corrida):
    inm = corrida["inmuebles"]
    assert len(inm) == 910 and inm["id_inmueble"].is_unique
    e = corrida["entradas"]["duplicados"]
    assert sorted(e["ids"]) == ["INM-00033", "INM-00122", "INM-00210", "INM-00307", "INM-00739"]


def test_coordenadas_corregidas(corrida):
    inm = corrida["inmuebles"]
    ids = ["INM-00067", "INM-00142", "INM-00259"]
    assert sorted(corrida["entradas"]["coordenadas"]["ids"]) == ids
    sub = inm[inm["id_inmueble"].isin(ids)]
    assert sub["latitud"].between(10.8, 11.1).all()
    assert sub["longitud"].between(-74.95, -74.7).all()


def test_barrios(corrida):
    inm = corrida["inmuebles"]
    assert not inm["barrio"].dropna().str.isupper().any()
    assert corrida["entradas"]["barrios"]["cantidad"] == 6


def test_imputacion(corrida):
    e = corrida["entradas"]["imputacion"]
    assert e["cantidad"] == 37
    assert e["celdas"] == {"material_predominante": 15, "estado_estructural": 22}
    inm = corrida["inmuebles"]
    assert inm["material_predominante"].notna().all()
    assert inm["estado_estructural"].notna().all()
    informales = inm[inm["tipo_ocupacion"].astype(str).str.lower().str.contains("informal")]
    if len(informales):
        assert informales["codigo_predial"].isna().all()
        assert informales["avaluo_catastral_cop"].isna().all()
    assert inm["fecha_ultima_visita"].isna().sum() > 0


def test_construccion_nueva(corrida):
    e = corrida["entradas"]["nuevas"]
    assert e["cantidad"] == 41
    assert e["nuevas_sin_visita"] == 30


def test_reporte_con_secciones(corrida):
    base = corrida["base"]
    for ruta in (base / "processed" / "reporte_limpieza.md", base / "docs" / "reporte_limpieza.md"):
        assert ruta.exists()
    txt = corrida["reporte"]
    for fr in ("FR-002", "FR-003", "FR-004", "FR-005", "FR-006"):
        assert re.search(rf"^### .*\({fr}\)", txt, re.M), fr


def test_tiempo_nfr002(tmp_path):
    t0 = time.time()
    lm.main(RAW, tmp_path / "p", tmp_path / "d", fecha_referencia=HOY)
    assert time.time() - t0 < 60


# ------------------------------------------------------------------ unitarias
def test_empate_gana_valor_mas_vulnerable():
    inm = pd.DataFrame({
        "id_inmueble": ["A", "B", "C", "D", "E"],
        "id_zona": ["Z1"] * 5,
        "material_predominante": ["Bloque/concreto", "Madera", None, None, None],
        "estado_estructural": ["Bueno", "Malo", "Bueno", "Malo", None],
    })
    out, ent = lm.imputar(inm)
    assert out.loc[2, "material_predominante"] == "Madera"
    assert out.loc[4, "estado_estructural"] == "Malo"
    assert ent["cantidad"] == 4
    assert out["dato_imputado"].tolist() == [False, False, True, True, True]


def test_moda_vulnerable_vacia():
    assert lm.moda_vulnerable(pd.Series([None, None], dtype=object), {}) is None


def test_columna_faltante_nombra_archivo_y_columna(tmp_path):
    for f in lm.ESQUEMA:
        (tmp_path / f).write_bytes((RAW / f).read_bytes())
    (tmp_path / lm.ARCHIVO_GEOJSON).write_bytes((RAW / lm.ARCHIVO_GEOJSON).read_bytes())
    df = pd.read_csv(tmp_path / "hogares.csv").drop(columns=["grupo_sisben"])
    df.to_csv(tmp_path / "hogares.csv", index=False)
    with pytest.raises(lm.EsquemaError) as exc:
        lm.cargar(tmp_path)
    assert "hogares.csv" in str(exc.value) and "grupo_sisben" in str(exc.value)


def test_archivo_faltante(tmp_path):
    with pytest.raises(lm.EsquemaError, match="inmuebles.csv"):
        lm.cargar(tmp_path)


def test_punto_fuera_de_poligono_distancia_positiva():
    poli = Polygon([(-74.80, 11.00), (-74.79, 11.00), (-74.79, 11.01), (-74.80, 11.01)])
    zonas = gpd.GeoDataFrame(
        {"id_zona": ["Z1"], "elemento": ["zona"], "nivel_amenaza": ["alta"]},
        geometry=[poli], crs="EPSG:4326",
    )
    inm = pd.DataFrame({
        "id_inmueble": ["DENTRO", "FUERA"], "id_zona": ["Z1", "Z1"],
        "latitud": [11.005, 11.005], "longitud": [-74.795, -74.78],
        "nivel_amenaza": ["alta", "alta"],
    })
    e_fuera, _ = lm.validar_geografia(inm, zonas)
    assert e_fuera["ids"] == ["FUERA"]
    m = re.search(r"([\d.]+) m al polígono", e_fuera["detalle"][0])
    # ~0.01 grado de longitud ~ 1.1 km
    assert m and 900 < float(m.group(1)) < 1300


# ------------------------------------------------------------- ronda de correcciones
def _inm_base(**kw):
    fila = {"id_inmueble": "A", "latitud": 11.0, "longitud": -74.8, "barrio": "Centro"}
    fila.update(kw)
    return fila


def test_determinismo_reportes(tmp_path):
    lm.main(RAW, tmp_path / "p1", None)
    lm.main(RAW, tmp_path / "p2", None)
    a = (tmp_path / "p1" / "reporte_limpieza.md").read_bytes()
    assert a == (tmp_path / "p2" / "reporte_limpieza.md").read_bytes()


@pytest.mark.parametrize("fecha,esperado", [(date(2026, 12, 9), 1), (date(2026, 12, 14), 0)])
def test_fecha_referencia_eventos_futuros(tmp_path, fecha, esperado):
    res = lm.main(RAW, tmp_path / "p", None, fecha_referencia=fecha)
    assert res["entradas"]["futuro"]["cantidad"] == esperado


def test_docs_dir_none_no_copia(tmp_path):
    lm.main(RAW, tmp_path / "p", None, fecha_referencia=HOY)
    assert (tmp_path / "p" / "reporte_limpieza.md").exists()
    assert not (tmp_path / "docs").exists()
    lm.main(RAW, tmp_path / "p", tmp_path / "docs", fecha_referencia=HOY)
    assert (tmp_path / "docs" / "reporte_limpieza.md").exists()


def test_id_repetido_con_contenido_distinto_se_marca():
    inm = pd.DataFrame([
        _inm_base(id_inmueble="X", barrio="Uno"),
        _inm_base(id_inmueble="X", barrio="Dos"),
        _inm_base(id_inmueble="Y"),
        _inm_base(id_inmueble="Y"),
    ])
    out, e = lm.quitar_duplicados(inm)
    assert e["ids"] == ["Y"] and len(out) == 3
    out, e2 = lm.marcar_conflictos_id(out)
    assert e2["ids"] == ["X"]
    assert out.loc[out["id_inmueble"] == "X", "id_conflicto"].all()
    assert not out.loc[out["id_inmueble"] == "Y", "id_conflicto"].any()


def test_latitud_nan_no_se_intercambia():
    inm = pd.DataFrame([_inm_base(id_inmueble="N", latitud=float("nan"), longitud=11.0)])
    out, e = lm.corregir_coordenadas(inm)
    assert e["cantidad"] == 0
    assert e["sin_coordenadas"] == ["N"]
    assert pd.isna(out.loc[0, "latitud"]) and out.loc[0, "longitud"] == 11.0
    assert any("N" in d and "sin latitud" in d for d in e["detalle"])


def test_barrio_no_reconocido_en_reporte(tmp_path):
    inm = pd.DataFrame([_inm_base(id_inmueble="B1", barrio="zzz barrio inventado")])
    out, e = lm.normalizar_barrios(inm, {"centro": "Centro"})
    assert out.loc[0, "barrio_no_reconocido"]
    assert any("Zzz Barrio Inventado" in d for d in e["detalle"])
    # extremo a extremo: barrio inventado en el CSV aparece en el reporte
    for f in list(lm.ESQUEMA) + [lm.ARCHIVO_GEOJSON]:
        (tmp_path / f).write_bytes((RAW / f).read_bytes())
    df = pd.read_csv(tmp_path / "inmuebles.csv", dtype={"codigo_predial": "string"})
    df.loc[0, "barrio"] = "Barrio Inventado Xyz"
    df.to_csv(tmp_path / "inmuebles.csv", index=False, encoding="utf-8")
    res = lm.main(tmp_path, tmp_path / "o", None, fecha_referencia=HOY)
    assert "Barrio Inventado Xyz" in res["reporte"]


def test_fecha_evento_no_interpretable_se_reporta():
    ev = pd.DataFrame({
        "id_evento": ["E1", "E2"], "fecha": ["2025-01-01", "no-es-fecha"],
        "barrio": ["Centro", "Centro"],
    })
    out, fut, bar, malas = lm.procesar_eventos(ev, {"centro": "Centro"}, HOY)
    assert malas["cantidad"] == 1 and malas["ids"] == ["E2"]
    assert "no-es-fecha" in malas["detalle"][0]


def test_csv_no_utf8_lanza_esquema_error(tmp_path):
    for f in list(lm.ESQUEMA) + [lm.ARCHIVO_GEOJSON]:
        (tmp_path / f).write_bytes((RAW / f).read_bytes())
    ruta = tmp_path / "costos_referencia.csv"
    ruta.write_bytes("intervencion,unidad,costo_referencia_cop\nMuro de contención,m,1\n".encode("cp1252"))
    with pytest.raises(lm.EsquemaError, match="costos_referencia.csv"):
        lm.cargar(tmp_path)


def test_reporte_con_tildes(corrida):
    assert "leídas" in corrida["reporte"]
    assert "técnica" in corrida["reporte"]


def test_cli_smoke(tmp_path):
    raiz = Path(__file__).resolve().parent.parent
    import subprocess, sys
    r = subprocess.run(
        [sys.executable, "-m", "pipeline.limpieza", "--out", str(tmp_path / "o"), "--sin-docs"],
        cwd=raiz, capture_output=True, text=True, encoding="utf-8",
    )
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "o" / "reporte_limpieza.md").exists()


def test_punto_en_borde_alta_media_compatible_con_ambos():
    media = Polygon([(-74.80, 11.00), (-74.78, 11.00), (-74.78, 11.02), (-74.80, 11.02)])
    alta = Polygon([(-74.795, 11.005), (-74.785, 11.005), (-74.785, 11.015), (-74.795, 11.015)])
    zonas = gpd.GeoDataFrame(
        {"id_zona": ["Z1", "Z1"], "elemento": ["zona", "zona"], "nivel_amenaza": ["media", "alta"]},
        geometry=[media, alta], crs="EPSG:4326",
    )
    # sobre el borde de alta, y bien adentro de alta
    inm = pd.DataFrame({
        "id_inmueble": ["BORDE_A", "BORDE_B", "ADENTRO"], "id_zona": ["Z1"] * 3,
        "latitud": [11.010, 11.010, 11.010], "longitud": [-74.795, -74.795, -74.790],
        "nivel_amenaza": ["alta", "media", "media"],
    })
    _, e_nivel = lm.validar_geografia(inm, zonas)
    assert e_nivel["ids"] == ["ADENTRO"]
