"""T-38: ayudas puras de capaEventos.js (ejecutadas con Node) y cableado en mapaRiesgo.jsx (texto fuente)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
MODULO = RAIZ / "assets" / "js" / "components" / "capaEventos.js"
MAPA = RAIZ / "assets" / "js" / "components" / "mapaRiesgo.jsx"


def _js(expr: str):
    """Evalúa `expr` (JS con acceso a `m` = módulo ESM) en Node y devuelve el JSON impreso."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node no está en el PATH")
    codigo = (f"const m = await import({json.dumps(MODULO.as_uri())});"
              f"console.log(JSON.stringify({expr}));")
    r = subprocess.run([node, "--input-type=module", "-e", codigo], capture_output=True, text=True,
                       encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _ev(tipo, fecha, zona="Z1"):
    return {"properties": {"tipo_evento": tipo, "fecha": fecha, "id_zona": zona}}


FAMILIAS_ESPERADAS = {
    "Inundación": ("inundacion", ["Inundación", "Encharcamiento", "Arrastre por corriente"]),
    "Deslizamiento": ("deslizamiento", ["Deslizamiento", "Agrietamiento de viviendas", "Caída de muro"]),
    "Incendio forestal": ("incendio_forestal", ["Incendio de cobertura vegetal", "Incendio que alcanzó viviendas"]),
}


@pytest.mark.parametrize("nombre", list(FAMILIAS_ESPERADAS))
def test_los_8_tipos_reales_mapean_a_sus_3_familias(nombre):
    ident, tipos = FAMILIAS_ESPERADAS[nombre]
    for tipo in tipos:
        f = _js(f"m.familiaDe({json.dumps(tipo)})")
        assert (f["id"], f["nombre"]) == (ident, nombre), tipo


def test_tipos_desconocidos_van_a_otro():
    assert _js('m.familiaDe("Terremoto").id') == "otro"
    assert _js("m.familiaDe(undefined).id") == "otro"
    assert _js("m.familiaDe(null).id") == "otro"


def test_grupos_de_tipos_descarta_vacios_y_manda_desconocidos_a_otro():
    evs = [_ev("Inundación", "2020-01-01"), _ev("Terremoto", "2020-01-01"), _ev(None, None)]
    g = _js(f"m.gruposDeTipos({json.dumps(evs)})")
    assert [x["id"] for x in g] == ["inundacion", "otro"]
    assert g[0]["tipos"] == ["Inundación"]
    assert sorted(g[1]["tipos"]) == ["Sin dato", "Terremoto"]
    assert _js("m.gruposDeTipos([])") == []


def test_anio_y_rango_de_anios():
    assert _js('m.anioDe("2020-05-01")') == 2020
    assert _js("m.anioDe(null)") is None
    assert _js('m.anioDe("sin fecha")') is None
    evs = [_ev("Inundación", "2016-05-01"), _ev("Inundación", None), _ev("Inundación", "2024-01-01")]
    assert _js(f"m.rangoDeAnios({json.dumps(evs)})") == [2016, 2024]
    assert _js("m.rangoDeAnios([])") is None


EVS = [_ev("Inundación", "2016-05-01"), _ev("Inundación", "2020-05-01"), _ev("Deslizamiento", "2020-06-01"),
       _ev("Inundación", None), _ev("Inundación", "2024-01-01")]


def _filtrar(tipos, desde, hasta, rango="[2016, 2024]"):
    f = f"{{tipos: new Set({json.dumps(tipos)}), desde: {desde}, hasta: {hasta}}}"
    return _js(f"m.filtrarEventos({json.dumps(EVS)}, {f}, {rango}).map(e => e.properties.fecha)")


def test_filtrar_por_tipo():
    assert _filtrar(["Deslizamiento"], 2016, 2024) == ["2020-06-01"]
    assert _filtrar([], 2016, 2024) == []


def test_filtrar_por_rango_de_anios():
    assert _filtrar(["Inundación"], 2020, 2020) == ["2020-05-01"]
    assert _filtrar(["Inundación"], 2016, 2020) == ["2016-05-01", "2020-05-01"]


def test_rango_nulo_mantiene_visibles_los_eventos_sin_fecha():
    assert _filtrar(["Inundación"], 2016, 2024, rango="null") == [
        "2016-05-01", "2020-05-01", None, "2024-01-01"]
    assert None in _filtrar(["Inundación"], 2016, 2024)  # rango completo
    assert None not in _filtrar(["Inundación"], 2017, 2024)  # rango recortado los oculta


def test_contar_por_zona():
    evs = [_ev("Inundación", "2020-01-01", "A"), _ev("Inundación", "2020-01-01", "A"), _ev("Inundación", "2020-01-01", "B")]
    assert _js(f"[...m.contarPorZona({json.dumps(evs)})]") == [["A", 2], ["B", 1]]
    assert _js("[...m.contarPorZona([])]") == []


@pytest.mark.parametrize("maximo, etiquetas", [
    (0, ["0"]),
    (4, ["0", "1 a 2", "3 a 4"]),
    (10, ["0", "1 a 4", "5 a 8", "9 a 10"]),
])
def test_clases_concentracion_etiquetas_sin_clases_inalcanzables(maximo, etiquetas):
    c = _js(f"m.clasesConcentracion({maximo})")
    assert [x["etiqueta"] for x in c] == etiquetas
    assert c[-1]["max"] == maximo  # la última clase llega justo al máximo: ninguna inalcanzable
    assert len({x["color"] for x in c}) == len(c)


@pytest.mark.parametrize("maximo", [0, 1, 3, 4, 10, 28])
def test_clases_concentracion_contiguas_y_cada_conteo_en_una_clase(maximo):
    c = _js(f"m.clasesConcentracion({maximo})")
    assert (c[0]["min"], c[0]["max"]) == (0, 0)
    for a, b in zip(c, c[1:]):
        assert b["min"] == a["max"] + 1
    for n in range(0, maximo + 1):
        assert sum(x["min"] <= n <= x["max"] for x in c) == 1


def test_color_concentracion_elige_la_clase_correcta():
    cols = _js("m.COLORES_CONCENTRACION")
    clases = _js("m.clasesConcentracion(10)")  # 0 | 1-4 | 5-8 | 9-10
    esperado = {0: cols[0], 1: cols[1], 4: cols[1], 5: cols[2], 8: cols[2], 9: cols[3], 10: cols[3]}
    for n, color in esperado.items():
        assert _js(f"m.colorConcentracion({n}, m.clasesConcentracion(10))") == color, n
    assert [x["color"] for x in clases] == cols
    # con máximo 4 solo hay 3 clases: 0 más claro, último tramo más oscuro
    assert _js("m.colorConcentracion(0, m.clasesConcentracion(4))") == cols[0]
    assert _js("m.colorConcentracion(4, m.clasesConcentracion(4))") == cols[3]
    # fuera de rango cae en la última clase
    assert _js("m.colorConcentracion(999, m.clasesConcentracion(10))") == cols[3]


# ---- Cableado en el mapa (texto fuente, comprobaciones tolerantes) ----------------------------

def test_mapa_registra_las_dos_capas_de_eventos():
    src = MAPA.read_text(encoding="utf-8")
    assert re.search(r"from\s+[\"']\./capaEventos(\.js)?[\"']", src)
    assert re.search(r"control\[\s*[\"']Eventos históricos[\"']\s*\]", src)
    assert re.search(r"control\[\s*[\"']Concentración de eventos por zona[\"']\s*\]", src)


def test_mapa_no_usa_innerhtml_ni_popups_con_cadenas():
    src = MAPA.read_text(encoding="utf-8")
    assert "innerHTML" not in src
    assert not re.search(r"bindPopup\(\s*[\"'`]", src)
