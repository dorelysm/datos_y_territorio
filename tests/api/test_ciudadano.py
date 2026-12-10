"""Cuentas de ciudadano: registro público, rutas propias y alertas simuladas."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text

CLAVE = "Clave-ciudadana-segura-1"


@pytest.fixture(autouse=True)
def _sin_limite_previo(fabrica):
    with fabrica() as db:
        db.execute(text("DELETE FROM registros_ciudadano"))
        db.commit()


@pytest.fixture
def barrio(fabrica):
    with fabrica() as db:
        return db.execute(text("SELECT barrio FROM inmuebles WHERE barrio IS NOT NULL ORDER BY barrio LIMIT 1")).scalar()


def _nombre():
    return f"ciu_{uuid.uuid4().hex[:10]}"


def _datos(barrio, **extra):
    return {"username": _nombre(), "password": CLAVE, "barrio": barrio, "acepta_aviso": True,
            "acepta_notificaciones": True, **extra}


def _registrar_y_entrar(cliente_nuevo, barrio, **extra):
    datos = _datos(barrio, **extra)
    c = cliente_nuevo()
    assert c.post("/api/auth/registro", json=datos).status_code == 201
    r = c.post("/api/auth/login", json={"username": datos["username"], "password": CLAVE})
    assert r.status_code == 200, r.text
    return c, r.json()["csrf_token"], datos["username"]


def test_registro_login_y_perfil(cliente_nuevo, barrio):
    c = cliente_nuevo()
    datos = _datos(barrio)
    r = c.post("/api/auth/registro", json=datos)
    assert r.status_code == 201 and r.json() == {"username": datos["username"], "rol": "ciudadano"}
    assert "password" not in r.text
    assert c.post("/api/auth/login", json={"username": datos["username"], "password": CLAVE}).status_code == 200
    p = c.get("/api/ciudadano/perfil")
    assert p.status_code == 200
    assert p.json() == {"username": datos["username"], "barrio": barrio, "acepta_notificaciones": True}


def test_registro_rechazos(cliente_nuevo, barrio):
    c = cliente_nuevo()
    assert c.post("/api/auth/registro", json=_datos(barrio, acepta_aviso=False)).status_code == 422
    assert c.post("/api/auth/registro", json=_datos("Barrio que no existe")).status_code == 422
    r = c.post("/api/auth/registro", json=_datos(barrio, rol="administrador"))
    assert r.status_code == 422  # el registro público no acepta un campo de rol


def test_registro_duplicado_409(cliente_nuevo, barrio):
    c = cliente_nuevo()
    datos = _datos(barrio)
    assert c.post("/api/auth/registro", json=datos).status_code == 201
    r = c.post("/api/auth/registro", json={**datos, "username": datos["username"].upper()})
    assert r.status_code == 409 and r.json()["detail"] == "Ese nombre de usuario no está disponible."


def test_ciudadano_solo_rutas_publicas(cliente_nuevo, barrio):
    c, _, _ = _registrar_y_entrar(cliente_nuevo, barrio)
    assert c.get("/api/inmuebles").status_code == 403
    assert c.get("/api/capas/inmuebles.geojson").status_code == 403
    assert c.get("/api/admin/usuarios").status_code == 403
    assert c.get("/api/publico/zonas").status_code == 200
    assert c.get("/api/publico/barrios").status_code == 200


def test_admin_crea_ciudadano_sin_perfil(entrar, cliente_nuevo, fabrica, barrio):
    admin, csrf = entrar("administrador")
    nombre = _nombre()
    r = admin.post("/api/admin/usuarios", json={"username": nombre, "password": CLAVE, "rol": "ciudadano"},
                   headers={"X-CSRF-Token": csrf})
    assert r.status_code == 201 and r.json()["rol"] == "ciudadano" and r.json()["aviso_aceptado_en"] is None
    c = cliente_nuevo()
    login = c.post("/api/auth/login", json={"username": nombre, "password": CLAVE})
    assert login.status_code == 200
    assert c.get("/api/ciudadano/perfil").status_code == 403  # primero debe aceptar el aviso
    h = {"X-CSRF-Token": login.json()["csrf_token"]}
    assert c.post("/api/auth/aceptar-aviso", headers=h).status_code == 200
    assert c.get("/api/ciudadano/perfil").json() == {"username": nombre, "barrio": None,
                                                     "acepta_notificaciones": False}
    r = c.put("/api/ciudadano/perfil", json={"barrio": barrio, "acepta_notificaciones": True}, headers=h)
    assert r.status_code == 200 and r.json()["barrio"] == barrio
    assert c.get("/api/ciudadano/perfil").json()["acepta_notificaciones"] is True


def test_simular_alerta_notifica_solo_a_quien_acepta(entrar, cliente_nuevo, barrio):
    si, csrf_si, _ = _registrar_y_entrar(cliente_nuevo, barrio)
    no, _, _ = _registrar_y_entrar(cliente_nuevo, barrio, acepta_notificaciones=False)
    admin, csrf = entrar("administrador")
    r = admin.post("/api/admin/simular-alerta", headers={"X-CSRF-Token": csrf},
                   json={"barrio": barrio, "tipo_amenaza": "inundacion", "nivel_amenaza": "alta"})
    assert r.status_code == 200 and r.json()["notificados"] >= 1
    lista = si.get("/api/ciudadano/notificaciones").json()
    assert len(lista) == 1 and lista[0]["titulo"].startswith("SIMULACIÓN:") and lista[0]["simulada"] is True
    assert "no se ha enviado ningún mensaje real" in lista[0]["mensaje"]
    assert no.get("/api/ciudadano/notificaciones").json() == []
    r = si.post(f"/api/ciudadano/notificaciones/{lista[0]['id']}/leida", headers={"X-CSRF-Token": csrf_si})
    assert r.status_code == 200 and r.json()["leida_en"] is not None


def test_no_se_toca_la_alerta_ajena(entrar, cliente_nuevo, barrio):
    a, _, _ = _registrar_y_entrar(cliente_nuevo, barrio)
    b, csrf_b, _ = _registrar_y_entrar(cliente_nuevo, barrio)
    admin, csrf = entrar("administrador")
    admin.post("/api/admin/simular-alerta", headers={"X-CSRF-Token": csrf},
               json={"barrio": barrio, "tipo_amenaza": "deslizamiento", "nivel_amenaza": "media"})
    id_a = a.get("/api/ciudadano/notificaciones").json()[0]["id"]
    assert b.post(f"/api/ciudadano/notificaciones/{id_a}/leida", headers={"X-CSRF-Token": csrf_b}).status_code == 404
    assert [n["id"] for n in b.get("/api/ciudadano/notificaciones").json()] != [id_a]
