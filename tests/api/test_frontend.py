"""Frontend servido por FastAPI: rutas, cabeceras de seguridad, traversal y limpieza del código heredado.

No necesita base de datos: la app se crea sin tocar la BD al arrancar."""
from __future__ import annotations

import re
import secrets
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from api.config import Settings
from api.main import create_app

RAIZ = Path(__file__).resolve().parents[2]
JS = RAIZ / "assets" / "js"


def _settings(**extra) -> Settings:
    return Settings(ENTORNO="dev", DATABASE_URL="postgresql+psycopg://x:x@localhost:1/x",
                    SECRET_KEY=secrets.token_urlsafe(48), DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
                    ADMIN_PASSWORD="", **extra)


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    """Interfaz mínima en una carpeta temporal: la prueba no depende de haber ejecutado `npm run build`."""
    carpeta = tmp_path_factory.mktemp("frontend")
    (carpeta / "index.html").write_text("<!DOCTYPE html><html><body><app></app></body></html>", encoding="utf-8")
    (carpeta / "assets" / "js").mkdir(parents=True)
    (carpeta / "assets" / "css").mkdir()
    (carpeta / "assets" / "js" / "main.js").write_text("console.log(1)", encoding="utf-8")
    (carpeta / "assets" / "css" / "styles.css").write_text("body{}", encoding="utf-8")
    return TestClient(create_app(_settings(FRONTEND_DIR=str(carpeta)), crear_en_arranque=False))


def _cabeceras_ok(r):
    csp = r.headers.get("content-security-policy", "")
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("referrer-policy")


def test_raiz_sirve_la_app(web):
    r = web.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "<app" in r.text


def test_index_html(web):
    assert web.get("/index.html").status_code == 200


def test_assets_estaticos(web):
    js = web.get("/assets/js/main.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert web.get("/assets/css/styles.css").status_code == 200


@pytest.mark.parametrize("ruta", ["/nada", "/x/y"])
def test_ruta_desconocida_404_con_spa(web, ruta):
    r = web.get(ruta)
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("text/html")
    assert r.text == web.get("/").text


def test_api_desconocida_json_404(web):
    r = web.get("/api/no-existe")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize("ruta", [
    "/assets/../api/config.py", "/assets/%2e%2e/api/config.py", "/assets/%2e%2e%2fapi%2fconfig.py",
    "/assets/..%2fapi%2fconfig.py", "/assets/..%5c..%5capi%5cconfig.py", "/assets/%2e%2e%5capi%5cconfig.py",
    "/assets/....//api/config.py", "/assets/js/../../api/config.py", "/assets//etc/passwd",
])
def test_traversal_bloqueado(web, ruta):
    r = web.get(ruta)
    assert r.status_code == 404
    assert "class Settings" not in r.text and "BaseSettings" not in r.text


def test_cabeceras_en_html_200(web):
    _cabeceras_ok(web.get("/"))


def test_cabeceras_en_404(web):
    _cabeceras_ok(web.get("/nada"))


def test_cabeceras_en_json_api(web):
    r = web.get("/api/no-existe")
    _cabeceras_ok(r)


def test_cabeceras_en_asset(web):
    _cabeceras_ok(web.get("/assets/js/main.js"))


def test_docs_sin_csp_con_nosniff(web):
    r = web.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers.get("x-content-type-options") == "nosniff"


def test_frontend_dir_vacio(tmp_path):
    c = TestClient(create_app(_settings(FRONTEND_DIR=str(tmp_path)), crear_en_arranque=False))
    r = c.get("/")
    assert r.status_code == 404
    assert "<app" not in r.text
    assert c.get("/api/no-existe").status_code == 404
    assert c.get("/api/no-existe").headers["content-type"].startswith("application/json")
    assert c.get("/openapi.json").status_code == 200
    assert c.get("/api/auth/yo").status_code in (401, 403)


def test_archivos_eliminados_no_se_sirven(web):
    assert web.get("/assets/fonts/artisual-deco.otf").status_code == 404
    assert web.get("/assets/js/services/storage.js").status_code == 404


def test_api_js_usa_endpoints_de_auth():
    src = (JS / "services" / "api.js").read_text(encoding="utf-8")
    assert "/api/register" not in src and "/api/login" not in src
    assert "/api/auth/" in src


def test_sin_innerhtml_con_interpolacion():
    """Ninguna asignación a innerHTML (hasta su ';') puede contener ${...}."""
    malos = []
    for f in [*JS.rglob("*.js"), *JS.rglob("*.jsx")]:
        txt = f.read_text(encoding="utf-8")
        for m in re.finditer(r"innerHTML\s*(?:\+)?=", txt):
            fin = txt.find(";", m.end())
            cuerpo = txt[m.end(): fin if fin != -1 else len(txt)]
            if "${" in cuerpo:
                malos.append(f"{f.relative_to(RAIZ)}:{txt.count(chr(10), 0, m.start()) + 1}")
    assert not malos, f"innerHTML con interpolación: {malos}"


def test_fuentes_sin_registro_ni_servidor_propio():
    """La interfaz usa solo /api/auth/*: sin /api/register, /api/login ni users.json."""
    for f in [*JS.rglob("*.js"), *JS.rglob("*.jsx")]:
        txt = f.read_text(encoding="utf-8")
        assert "/api/register" not in txt and "/api/login" not in txt and "users.json" not in txt, f.name
    assert not (JS / "layouts" / "register.jsx").exists()
    assert not (RAIZ / "server.js").exists()


def test_frontend_por_defecto_es_dist_si_existe(tmp_path, monkeypatch):
    from api import config
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    assert _settings().carpeta_frontend == tmp_path
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "index.html").write_text("x", encoding="utf-8")
    assert _settings().carpeta_frontend == tmp_path / "dist"


# ---- Mapa (Leaflet + OpenStreetMap) -----------------------------------------------------

def _directivas(csp: str) -> dict[str, list[str]]:
    out = {}
    for parte in csp.split(";"):
        trozos = parte.split()
        if trozos:
            out[trozos[0]] = trozos[1:]
    return out


def test_csp_solo_abre_img_src_para_teselas_osm(web):
    csp = web.get("/").headers["content-security-policy"]
    d = _directivas(csp)
    assert d["img-src"] == ["'self'", "data:", "https://tile.openstreetmap.org"]
    for nombre in ("script-src", "style-src", "connect-src"):
        assert d[nombre] == ["'self'"], nombre
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp


def _fuentes_js():
    return [f for f in [*JS.rglob("*.js"), *JS.rglob("*.jsx")] if "node_modules" not in f.parts and "dist" not in f.parts]


def test_sin_html_en_popups_ni_innerhtml_peligroso():
    """Los popups reciben nodos DOM (textContent), nunca cadenas ni plantillas: bindPopup(string) usa innerHTML."""
    malos = []
    patron = re.compile(r"\b(?:bindPopup|bindTooltip|setContent)\s*\(\s*[\"'`]")
    for f in _fuentes_js():
        txt = f.read_text(encoding="utf-8")
        for m in patron.finditer(txt):
            malos.append(f"{f.relative_to(RAIZ)}:{txt.count(chr(10), 0, m.start()) + 1}")
        assert "dangerouslySetInnerHTML" not in txt, f.name
        assert "innerHTML" not in txt and "outerHTML" not in txt, f.name
    assert not malos, f"HTML como cadena en popups/tooltips: {malos}"


def test_sin_scripts_ni_estilos_de_cdn():
    cdn = re.compile(r"https?://[^\s\"'`)]*(?:unpkg|cdnjs|jsdelivr|cdn\.)[^\s\"'`)]*", re.I)
    archivos = [RAIZ / "index.html", *_fuentes_js(), *(RAIZ / "assets" / "css").rglob("*.css")]
    for f in archivos:
        if f.exists():
            assert not cdn.search(f.read_text(encoding="utf-8")), f.name


def test_mapa_usa_helpers_de_api_y_leaflet_fijado():
    api = (JS / "services" / "api.js").read_text(encoding="utf-8")
    for fn, capa in (("obtenerZonas", "zonas"), ("obtenerCauces", "cauces"), ("obtenerInmuebles", "inmuebles")):
        assert re.search(rf"export const {fn}\s*=.*/api/capas/{capa}\.geojson", api), fn
    mapa = (JS / "components" / "mapaRiesgo.jsx").read_text(encoding="utf-8")
    assert "services/api.js" in mapa and "fetch(" not in mapa
    import json
    dep = json.loads((RAIZ / "package.json").read_text(encoding="utf-8"))["dependencies"]["leaflet"]
    assert re.fullmatch(r"[\^~]?1\.9\.\d+", dep), dep
