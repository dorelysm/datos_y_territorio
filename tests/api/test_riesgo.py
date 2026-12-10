"""GET /api/riesgo/zonas: solo analista y administrador; los endpoints públicos no exponen el modelo."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

CLAVE = "Clave-ciudadana-segura-1"
PROHIBIDAS = ("puntaje", "vuln_social", "vuln_fisica", "exposicion", "top_variables", "nivel_riesgo")


@pytest.fixture(autouse=True)
def limpiar_ciudadanos(fabrica):
    """Quita los ciudadanos de prueba (y sus sesiones y perfiles) para no dejar estado a otros archivos."""
    yield
    with fabrica() as db:
        ids = "SELECT id FROM usuarios WHERE username LIKE 'ciu\_%'"
        for tabla in ("sesiones", "perfiles_ciudadano"):
            db.execute(text(f"DELETE FROM {tabla} WHERE usuario_id IN ({ids})"))
        db.execute(text("DELETE FROM usuarios WHERE username LIKE 'ciu\_%'"))
        db.commit()


@pytest.fixture
def barrio(fabrica):
    with fabrica() as db:
        return db.execute(text("SELECT barrio FROM inmuebles WHERE barrio IS NOT NULL ORDER BY barrio LIMIT 1")).scalar()


def _ciudadano(cliente_nuevo, fabrica, barrio):
    with fabrica() as db:
        db.execute(text("DELETE FROM registros_ciudadano"))
        db.commit()
    nombre = f"ciu_{uuid.uuid4().hex[:10]}"
    c = cliente_nuevo()
    r = c.post("/api/auth/registro", json={"username": nombre, "password": CLAVE, "barrio": barrio,
                                            "acepta_aviso": True, "acepta_notificaciones": True})
    assert r.status_code == 201, r.text
    assert c.post("/api/auth/login", json={"username": nombre, "password": CLAVE}).status_code == 200
    return c


def test_riesgo_zonas_exige_sesion_y_rol(cliente_nuevo, entrar, fabrica, barrio):
    assert cliente_nuevo().get("/api/riesgo/zonas").status_code == 401
    assert _ciudadano(cliente_nuevo, fabrica, barrio).get("/api/riesgo/zonas").status_code == 403
    assert entrar("tecnico")[0].get("/api/riesgo/zonas").status_code == 403


@pytest.mark.parametrize("rol", ["analista", "administrador"])
def test_riesgo_zonas_ok_para_analista_y_administrador(entrar, rol):
    r = entrar(rol)[0].get("/api/riesgo/zonas")
    assert r.status_code == 200, r.text
    zonas = r.json()
    assert isinstance(zonas, list)
    for z in zonas:
        assert {"id_zona", "num_inmuebles", "amenaza", "vuln_fisica", "vuln_social", "exposicion",
                "puntaje", "niveles"} <= set(z)
        for k in ("amenaza", "vuln_fisica", "vuln_social", "exposicion"):
            assert 0 <= z[k] <= 100
        assert set(z["niveles"]) == {"critico", "alto", "medio", "bajo"}
        assert sum(z["niveles"].values()) == z["num_inmuebles"]


def test_endpoints_publicos_no_incluyen_el_modelo(cliente_nuevo):
    c = cliente_nuevo()
    for ruta in ("/api/publico/zonas", "/api/publico/barrios", "/api/capas/zonas.geojson",
                 "/api/capas/eventos.geojson"):
        r = c.get(ruta)
        assert r.status_code == 200, ruta
        cuerpo = r.text.lower()
        for clave in PROHIBIDAS:
            assert clave not in cuerpo, f"{ruta} expone {clave}"


def test_capa_de_inmuebles_con_modelo_solo_para_analista(cliente_nuevo, entrar, fabrica, barrio):
    assert cliente_nuevo().get("/api/capas/inmuebles.geojson").status_code == 401
    assert _ciudadano(cliente_nuevo, fabrica, barrio).get("/api/capas/inmuebles.geojson").status_code == 403
    r = entrar("analista")[0].get("/api/capas/inmuebles.geojson")
    assert r.status_code == 200
    props = r.json()["features"][0]["properties"]
    assert {"puntaje", "nivel_riesgo", "amenaza", "vuln_fisica", "vuln_social", "exposicion",
            "top_variables"} <= set(props)
    assert len(props["top_variables"]) <= 3
    assert not any(k in props for k in ("num_personas", "hogares", "grupo_sisben", "tenencia"))
