"""Rediseño UX del panel de analista/administrador: comprobaciones sobre el texto fuente (sin navegador)."""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
JS = RAIZ / "assets" / "js"
COMP = JS / "components"
CSS = (RAIZ / "assets" / "css" / "styles.css").read_text(encoding="utf-8")


def _t(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8")


MAPA = _t(COMP / "mapaRiesgo.jsx")
PANEL = _t(COMP / "panelLateral.jsx")
ADMIN = _t(JS / "layouts" / "admin.jsx")
LISTA = _t(COMP / "listaZonas.jsx")
TABLAS = _t(COMP / "tablasMapa.jsx")
COMUN = _t(COMP / "mapaComun.js")
LEYENDA = _t(COMP / "leyendaMapa.jsx")


def _bloque_css(selector: str) -> str:
    """Cuerpo de la primera regla cuyo selector (lista) contiene `selector` exacto."""
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
        if selector in [s.strip() for s in m.group(1).split(",")]:
            return m.group(2)
    return ""


def test_sin_control_de_capas_de_leaflet_en_el_panel():
    assert "L.control.layers" not in MAPA
    assert "control.layers" not in MAPA


def test_interruptores_para_las_cinco_capas_con_nombres_en_espanol():
    for nombre in ("Zonas de amenaza", "Cauces", "Inmuebles", "Eventos históricos",
                   "Concentración de eventos por zona"):
        assert nombre in COMUN, nombre
    assert 'role="switch"' in MAPA and 'type="checkbox"' in MAPA
    # el nombre accesible viene del texto de la etiqueta que envuelve el interruptor
    assert re.search(r"<label[^>]*>\s*<input[^>]*role=\"switch\"", MAPA)
    assert re.search(r"\{nombre\}\s*</label>", MAPA)
    assert "Capas" in MAPA


def test_eventos_y_concentracion_empiezan_apagados():
    m = re.search(r"CAPAS_INICIALES\s*=\s*\{(.*?)\}", MAPA, re.S)
    assert m
    cuerpo = m.group(1)
    assert re.search(r"CAPA_EVENTOS\]?\s*:\s*false", cuerpo)
    assert re.search(r"CAPA_CONCENTRACION\]?\s*:\s*false", cuerpo)
    assert not re.search(r"CAPA_ZONAS\]?\s*:\s*false", cuerpo)


def test_boton_de_plegar_con_aria_expanded_y_controls():
    assert re.search(r"aria-expanded=\{[^}]+\}", PANEL)
    m = re.search(r'aria-controls="([^"]+)"', PANEL)
    assert m
    assert f'id="{m.group(1)}"' in PANEL
    assert "Plegar panel" in PANEL and "Mostrar panel" in PANEL


def test_plegado_se_guarda_en_localstorage_con_try_catch():
    assert "localStorage.getItem" in PANEL and "localStorage.setItem" in PANEL
    for llamada in ("localStorage.getItem", "localStorage.setItem"):
        i = PANEL.index(llamada)
        previo = PANEL[max(0, i - 200):i]
        assert "try" in previo, llamada
    assert len(re.findall(r"\bcatch\b", PANEL)) >= 2


def test_cajon_movil_cierra_con_escape_y_devuelve_el_foco():
    assert re.search(r'e\.key\s*===\s*"Escape"', PANEL)
    assert "addEventListener(\"keydown\"" in PANEL and "removeEventListener(\"keydown\"" in PANEL
    assert re.search(r"\.focus\(\)", PANEL), "el foco entra al cajón"
    # al cerrar, el foco vuelve al botón que lo abrió
    assert re.search(r"\.current\?\.focus\(\)", ADMIN)
    assert 'aria-expanded={cajon}' in ADMIN and 'aria-controls="panel-lateral"' in ADMIN
    assert 'id="panel-lateral"' in PANEL


def test_mapa_inerte_mientras_el_cajon_esta_abierto():
    assert re.search(r"inert=\{[^}]*(panelMovil|cajon)[^}]*\}", MAPA) or "aria-hidden" in MAPA


def test_zonas_son_botones_y_siguen_las_tablas_accesibles():
    assert re.search(r'<button type="button"[^>]*onClick', LISTA)
    assert "<a " not in LISTA
    assert "<caption>" in TABLAS
    assert len(re.findall(r"<caption", TABLAS)) >= 2  # tabla de zonas y de eventos
    assert 'scope="col"' in TABLAS and 'scope="row"' in TABLAS
    assert len(re.findall(r"<table", TABLAS)) == 2


def test_leyenda_y_popups_sin_html_en_cadenas():
    for ruta in JS.rglob("*"):
        if ruta.suffix in (".js", ".jsx") and ruta.name != "main.js" and "node_modules" not in ruta.parts:
            texto = _t(ruta)
            assert "dangerouslySetInnerHTML" not in texto, ruta
            assert "innerHTML" not in texto, ruta
    assert "<ul" in LEYENDA  # la leyenda es JSX
    assert "textContent" in MAPA
    assert "L.DomUtil" in MAPA or "createElement" in MAPA


def test_edificio_decorativo_en_el_panel_y_oculto_plegado_y_en_pantallas_bajas():
    img = re.search(r"<img[^>]*edificio-garcia[^>]*>", PANEL)
    assert img and 'alt=""' in img.group(0)
    # el pie (con el edificio) no se muestra plegado
    assert re.search(r'className="panel-pie"[^>]*hidden=\{recogido\}', PANEL)
    assert re.search(r"\.panel-pie\[hidden\]", CSS)
    media = re.search(r"@media\s*\(max-height:\s*700px\)\s*\{(.*?)\n\}", CSS, re.S)
    assert media and ".panel-pie" in media.group(1) and "display: none" in media.group(1)


def test_movimiento_reducido_en_flyto_y_fitbounds():
    assert "prefers-reduced-motion: reduce" in MAPA
    assert re.search(r"animate:\s*!quieto\(\)|animate:\s*false", MAPA)
    # la animación de vuelo solo ocurre si no se pidió movimiento reducido
    assert re.search(r"if\s*\(a\.quieto\(\)\)[^;]*fitBounds[^;]*animate:\s*false", MAPA)
    assert re.search(r"else[^;]*flyToBounds", MAPA)
    # no hay llamadas flyTo/flyToBounds fuera de esa rama
    assert len(re.findall(r"flyTo", MAPA)) == 1


def test_una_sola_region_viva_para_el_conteo_de_eventos():
    vivas = []
    for ruta in COMP.glob("*.jsx"):
        if ruta.name in ("mapaCiudadano.jsx",):
            continue
        for m in re.finditer(r"aria-live=|role=\"status\"|role=\"alert\"", _t(ruta)):
            vivas.append((ruta.name, m.group(0)))
    conteo = _t(COMP / "filtrosEventos.jsx")
    assert len(re.findall(r"aria-live=", conteo)) == 1
    assert len(re.findall(r"aria-live=", MAPA + PANEL + LISTA + TABLAS + LEYENDA)) == 0
    # el conteo de eventos visibles del resumen no es una región viva
    assert not re.search(r"eventos visibles[^\n]*aria-live", MAPA)


def test_puerta_de_aviso_envuelve_el_mapa():
    assert re.search(r"<PuertaAviso[^>]*>\s*<MapaRiesgo", ADMIN)
    assert "</PuertaAviso>" in ADMIN


def test_css_mapa_a_altura_de_ventana_y_layout_en_grid():
    t = _bloque_css(".tablero")
    assert "100dvh" in t and "100vh" in t
    assert t.index("100vh") < t.index("100dvh"), "100vh de respaldo antes de 100dvh"
    g = _bloque_css(".panel-grid")
    assert "display: grid" in g and "grid-template-columns" in g


def test_css_sin_overflow_x_oculto_en_el_documento():
    for sel in ("html", "body", ".tablero", ".panel-grid", ".panel-cuerpo", ".mapa-marco"):
        assert not re.search(r"overflow(-x)?:\s*hidden", _bloque_css(sel)) or sel == ".tablero", sel
    assert not re.search(r"overflow-x:\s*hidden", _bloque_css("body"))
    assert not re.search(r"overflow-x:\s*hidden", _bloque_css("html"))
