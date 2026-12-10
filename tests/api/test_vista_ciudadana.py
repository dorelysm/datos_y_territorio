"""T-42: vista ciudadana sin sesión y aviso de privacidad, comprobados sobre el texto fuente del frontend.

No necesita base de datos. El contrato anónimo del backend (/api/publico/*, sin coordenadas ni campos de hogar)
ya lo cubre tests/api/test_bloque_b.py (test_agregados_sin_conteos_pequenos_ni_datos_sensibles, test_consulta_*)."""
from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "assets" / "js"
NUEVOS = ["layouts/ciudadano.jsx", "components/mapaCiudadano.jsx", "components/avisoPrivacidad.jsx"]
PERMITIDOS_API = {"obtenerZonas", "obtenerCauces", "obtenerPublicoZonas", "consultarDireccion"}
PROHIBIDOS = ["inmuebles.geojson", "eventos.geojson", "obtenerInmuebles", "obtenerEventos", "/api/admin",
              "/api/analista", "/api/auth/yo", "obtenerUsuarios"]


def _src(rel: str) -> str:
    return (JS / rel).read_text(encoding="utf-8")


def _cierre(rel: str, visto: set[str] | None = None) -> dict[str, str]:
    """Archivo y todo lo que importa de forma relativa dentro de assets/js."""
    visto = {} if visto is None else visto
    ruta = (JS / rel).resolve()
    clave = ruta.relative_to(JS.resolve()).as_posix()
    if clave in visto:
        return visto
    visto[clave] = ruta.read_text(encoding="utf-8")
    for m in re.finditer(r"""from\s+["'](\.[^"']+\.jsx?)["']|import\s+["'](\.[^"']+\.jsx?)["']""", visto[clave]):
        destino = (ruta.parent / (m.group(1) or m.group(2))).resolve()
        _cierre(destino.relative_to(JS.resolve()).as_posix(), visto)
    return visto


def _importados_de_api(texto: str) -> set[str]:
    nombres: set[str] = set()
    for m in re.finditer(r"import\s*\{([^}]*)\}\s*from\s*[\"'][^\"']*services/api\.js[\"']", texto):
        nombres |= {n.strip() for n in m.group(1).split(",") if n.strip()}
    return nombres


def test_main_conoce_ruta_ciudadana_sin_sesion():
    m = _src("main.jsx")
    assert '"#/ciudadano"' in m
    assert "CiudadanoLayout" in m and "<CiudadanoLayout" in m
    # La vista pública no espera a /api/auth/yo ni exige usuario.
    assert re.search(r"checking\s*=\s*user === undefined && !citizen", m)
    assert re.search(r"else if \(citizen\) view = <CiudadanoLayout\s*/>", m)
    assert m.index("citizen) view = <CiudadanoLayout") < m.index("<LoginLayout")


def test_vista_ciudadana_no_toca_datos_autenticados():
    for rel in ("layouts/ciudadano.jsx", "components/mapaCiudadano.jsx"):
        for archivo, texto in _cierre(rel).items():
            if archivo == "services/api.js":
                continue  # define todos los ayudantes; lo que importa es cuáles se importan (test siguiente)
            for prohibido in PROHIBIDOS:
                assert prohibido not in texto, f"{archivo} (desde {rel}) usa {prohibido}"


def test_vista_ciudadana_usa_solo_ayudantes_publicos():
    usados = set()
    for rel in ("layouts/ciudadano.jsx", "components/mapaCiudadano.jsx"):
        importados = _importados_de_api(_src(rel))
        assert importados <= PERMITIDOS_API, (rel, importados - PERMITIDOS_API)
        usados |= importados
    assert usados == PERMITIDOS_API
    # El aviso solo usa aceptarAviso dentro de PuertaAviso, que la vista ciudadana no renderiza.
    assert "PuertaAviso" not in _src("layouts/ciudadano.jsx")
    assert "<MapaRiesgo" not in _src("layouts/ciudadano.jsx")


def test_sin_innerhtml_en_archivos_nuevos():
    for rel in NUEVOS:
        t = _src(rel)
        assert "innerHTML" not in t and "dangerouslySetInnerHTML" not in t, rel
        assert "outerHTML" not in t and "insertAdjacentHTML" not in t, rel


def test_consultar_direccion_codifica_el_parametro():
    api = _src("services/api.js")
    m = re.search(r"export const consultarDireccion[^\n]*\n?[^\n]*", api)
    assert m and "encodeURIComponent(direccion)" in m.group(0)
    assert "/api/publico/consulta?direccion=${" in m.group(0)


def test_aviso_de_privacidad_contenido():
    t = _src("components/avisoPrivacidad.jsx").lower()
    for palabra in ("responsable", "finalidad", "datos", "consultar", "corregir", "supresión"):
        assert palabra in t, palabra


def test_aviso_sin_contacto_inventado():
    t = _src("components/avisoPrivacidad.jsx")
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), "correo"
    assert not re.search(r"https?://|www\.", t), "URL"
    assert not re.search(r"(?<![\w.])\+?\d[\d\s().-]{6,}\d", t), "teléfono"


def test_admin_envuelve_el_panel_en_puerta_aviso():
    a = _src("layouts/admin.jsx")
    assert re.search(r"import\s*\{\s*PuertaAviso\s*\}\s*from\s*\"../components/avisoPrivacidad.jsx\"", a)
    abre, cierra = a.index("<PuertaAviso"), a.index("</PuertaAviso>")
    assert "<MapaRiesgo" in a[abre:cierra]


def test_login_enlaza_a_la_vista_ciudadana():
    assert 'href="#/ciudadano"' in _src("layouts/login.jsx")


def test_vista_ciudadana_muestra_enlace_al_aviso():
    assert "<EnlaceAviso" in _src("layouts/ciudadano.jsx")
