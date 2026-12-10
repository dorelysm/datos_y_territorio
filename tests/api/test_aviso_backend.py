"""NFR-016 en el backend: sin aviso de privacidad aceptado, las rutas con rol responden 403."""
from __future__ import annotations

import pytest

DETALLE = "Debes aceptar el aviso de privacidad antes de usar el sistema."
RUTAS = [
    ("analista", "/api/inmuebles"),
    ("analista", "/api/capas/inmuebles.geojson"),
    ("analista", "/api/zonas"),
    ("administrador", "/api/admin/bitacora"),
    ("tecnico", "/api/campo/mi-lista"),
]


def _csrf(csrf):
    return {"X-CSRF-Token": csrf}


@pytest.mark.parametrize("rol,ruta", RUTAS)
def test_sin_aviso_bloquea_rutas_con_rol(entrar, sin_aviso, rol, ruta):
    sin_aviso(rol)
    c, _ = entrar(rol)
    r = c.get(ruta)
    assert r.status_code == 403
    assert r.json()["detail"] == DETALLE
    assert r.headers.get("X-Aviso-Pendiente") == "1"


@pytest.mark.parametrize("rol,ruta", RUTAS)
def test_con_aviso_aceptado_responde_200(entrar, sin_aviso, rol, ruta):
    sin_aviso(rol)
    c, csrf = entrar(rol)
    assert c.get(ruta).status_code == 403
    assert c.post("/api/auth/aceptar-aviso", headers=_csrf(csrf)).status_code == 200
    r = c.get(ruta)
    assert r.status_code == 200, r.text
    assert "X-Aviso-Pendiente" not in r.headers


def test_rutas_de_sesion_siguen_abiertas_sin_aviso(entrar, sin_aviso):
    sin_aviso("analista")
    c, csrf = entrar("analista")
    r = c.get("/api/auth/yo")
    assert r.status_code == 200 and r.json()["usuario"]["aviso_aceptado_en"] is None
    assert c.post("/api/auth/aceptar-aviso", headers=_csrf(csrf)).status_code == 200
    assert c.get("/api/auth/yo").json()["usuario"]["aviso_aceptado_en"] is not None


def test_logout_sin_aviso(entrar, sin_aviso):
    sin_aviso("analista")
    c, csrf = entrar("analista")
    assert c.post("/api/auth/logout", headers=_csrf(csrf)).status_code == 200
    assert c.get("/api/auth/yo").status_code == 401


def test_sin_sesion_sigue_siendo_401(cliente_nuevo):
    assert cliente_nuevo().get("/api/inmuebles").status_code == 401


def test_rol_incorrecto_sigue_dando_403_con_mensaje_de_rol(entrar):
    c, _ = entrar("tecnico")  # aviso aceptado por defecto
    r = c.get("/api/admin/bitacora")
    assert r.status_code == 403
    assert r.json()["detail"] != DETALLE
    assert "X-Aviso-Pendiente" not in r.headers


def test_rol_incorrecto_tras_aceptar_aviso(entrar, sin_aviso):
    sin_aviso("tecnico")
    c, csrf = entrar("tecnico")
    assert c.get("/api/admin/bitacora").json()["detail"] == DETALLE  # primero el aviso
    c.post("/api/auth/aceptar-aviso", headers=_csrf(csrf))
    r = c.get("/api/admin/bitacora")
    assert r.status_code == 403 and r.json()["detail"] != DETALLE


def test_rutas_publicas_no_exigen_aviso(cliente_nuevo, entrar, sin_aviso):
    sin_aviso("analista")
    anonimo = cliente_nuevo()
    c, _ = entrar("analista")
    for cli in (anonimo, c):
        assert cli.get("/api/publico/zonas").status_code == 200
        assert cli.get("/api/capas/zonas.geojson").status_code == 200


def test_ingesta_de_campo_solo_con_token_no_exige_aviso(cliente_nuevo):
    # Sin token sigue fallando por el token, nunca por el aviso.
    r = cliente_nuevo().post("/api/campo/visitas", json={"visitas": []})
    assert r.status_code in (401, 403, 422, 503)  # 503: CAMPO_INGEST_TOKEN vacío en pruebas
    assert r.headers.get("X-Aviso-Pendiente") is None
    assert DETALLE not in r.text
