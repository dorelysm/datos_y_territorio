"""Pruebas del bloque A: carga, cifrado, autenticación, roles, CSRF y documentación."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from tests.api.conftest import CLAVES, PROCESADOS, USUARIOS

CAMPOS_HOGAR = {"grupo_sisben", "tenencia", "telefono", "telefono_enmascarado", "jefe_hogar_sexo",
                "canal_contacto_preferido", "id_hogar"}


def _claves_json(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _claves_json(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _claves_json(v)


# ---- Carga -----------------------------------------------------------------------------

def test_conteos_de_carga(datos_cargados):
    assert datos_cargados["inmuebles"] == 910
    assert datos_cargados["hogares"] == 1220


def test_carga_en_base(fabrica, datos_cargados):
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM inmuebles")).scalar() == 910
        assert db.execute(text("SELECT count(*) FROM hogares")).scalar() == 1220
        assert db.execute(text("SELECT count(*) FROM poblacion_inmueble")).scalar() == 910


def test_recarga_idempotente(fabrica, settings, datos_cargados):
    from api.carga import cargar
    with fabrica() as db:
        again = cargar(db, settings, PROCESADOS, origen="pruebas-recarga")
    assert again["inmuebles"] == 910 and again["hogares"] == 1220
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM inmuebles")).scalar() == 910
        assert db.execute(text("SELECT count(*) FROM hogares")).scalar() == 1220
        assert db.execute(text("SELECT count(*) FROM poblacion_inmueble")).scalar() == 910


# ---- Cifrado y contraseñas -------------------------------------------------------------

def test_columnas_sensibles_cifradas(fabrica, settings, datos_cargados):
    with PROCESADOS.joinpath("hogares_limpios.csv").open(encoding="utf-8", newline="") as f:
        original = next(csv.DictReader(f))
    with fabrica() as db:
        fila = db.execute(text(
            "SELECT telefono_enmascarado_cifrado, grupo_sisben_cifrado, tenencia_cifrado "
            "FROM hogares WHERE id_hogar = :i"), {"i": original["id_hogar"]}).one()
    fernet = Fernet(settings.DATA_ENCRYPTION_KEY.encode())
    for dato, campo in zip(fila, ("telefono_enmascarado", "grupo_sisben", "tenencia")):
        esperado = original[campo].strip()
        if not esperado:
            continue
        assert isinstance(bytes(dato), bytes)
        assert esperado.encode() not in bytes(dato)
        assert fernet.decrypt(bytes(dato)).decode() == esperado


def test_ninguna_columna_sensible_en_claro(fabrica, datos_cargados):
    """Las columnas del esquema de hogares no incluyen versiones sin cifrar."""
    with fabrica() as db:
        cols = {r[0] for r in db.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name='hogares'"))}
    assert not ({"grupo_sisben", "tenencia", "telefono_enmascarado", "jefe_hogar_sexo"} & cols)


def test_contrasenas_argon2(fabrica, datos_cargados):
    with fabrica() as db:
        filas = db.execute(text("SELECT username, password_hash FROM usuarios")).all()
    assert len(filas) == 3
    claves = set(CLAVES.values())
    for _, h in filas:
        assert h.startswith("$argon2")
        assert h not in claves


# ---- Login -----------------------------------------------------------------------------

def test_login_ok_cookie_httponly(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    r = c.post("/api/auth/login", json={"username": USUARIOS["analista"], "password": CLAVES["analista"]})
    assert r.status_code == 200
    set_cookie = r.headers["set-cookie"].lower()
    assert "sesion=" in set_cookie and "httponly" in set_cookie and "samesite=lax" in set_cookie
    assert r.json()["usuario"]["rol"] == "analista"
    assert r.json()["csrf_token"]


def test_login_fallido_respuesta_identica(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    mala = c.post("/api/auth/login", json={"username": USUARIOS["analista"], "password": "incorrecta"})
    inexistente = c.post("/api/auth/login", json={"username": "no_existe", "password": "incorrecta"})
    assert mala.status_code == inexistente.status_code == 401
    assert mala.json() == inexistente.json()
    assert "sesion" not in mala.headers.get("set-cookie", "")


def test_usuario_desactivado_no_entra(cliente_nuevo, fabrica, datos_cargados):
    with fabrica() as db:
        db.execute(text("UPDATE usuarios SET activo=false WHERE username=:u"), {"u": USUARIOS["tecnico"]})
        db.commit()
    try:
        r = cliente_nuevo().post("/api/auth/login",
                                 json={"username": USUARIOS["tecnico"], "password": CLAVES["tecnico"]})
        assert r.status_code == 401
    finally:
        with fabrica() as db:
            db.execute(text("UPDATE usuarios SET activo=true WHERE username=:u"), {"u": USUARIOS["tecnico"]})
            db.commit()


# ---- Acceso por rol --------------------------------------------------------------------

def test_sin_sesion_401(cliente_nuevo, datos_cargados):
    assert cliente_nuevo().get("/api/inmuebles").status_code == 401


@pytest.mark.parametrize("ruta", ["/api/inmuebles", "/api/inmuebles/{id}", "/api/resultados", "/api/plan"])
def test_tecnico_403(entrar, ruta, datos_cargados):
    c, _ = entrar("tecnico")
    assert c.get(ruta.format(id="INM-0001")).status_code == 403


@pytest.mark.parametrize("rol", ["analista", "administrador"])
def test_roles_con_acceso_a_inmuebles(entrar, rol, datos_cargados):
    c, _ = entrar(rol)
    r = c.get("/api/inmuebles", params={"limit": 5})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == 910 and len(cuerpo["items"]) == 5


def test_detalle_con_poblacion_y_sin_hogares(entrar, datos_cargados):
    c, _ = entrar("analista")
    primero = c.get("/api/inmuebles", params={"limit": 1}).json()["items"][0]
    r = c.get(f"/api/inmuebles/{primero['id_inmueble']}")
    assert r.status_code == 200
    pob = r.json()["poblacion"]
    assert pob is not None and {"num_hogares", "num_personas", "menores_5"} <= set(pob)
    assert c.get("/api/inmuebles/NO-EXISTE").status_code == 404


def test_respuestas_sin_campos_de_hogar(entrar, datos_cargados):
    c, _ = entrar("administrador")
    lista = c.get("/api/inmuebles", params={"limit": 20}).json()
    ident = lista["items"][0]["id_inmueble"]
    detalle = c.get(f"/api/inmuebles/{ident}").json()
    for cuerpo in (lista, detalle):
        assert not (CAMPOS_HOGAR & set(_claves_json(cuerpo)))


@pytest.mark.parametrize("rol", ["analista", "administrador"])
@pytest.mark.parametrize("ruta", ["/api/resultados", "/api/plan"])
def test_resultados_y_plan_409_vacios(entrar, rol, ruta, datos_cargados):
    c, _ = entrar(rol)
    assert c.get(ruta).status_code == 409


# ---- CSRF y sesiones -------------------------------------------------------------------

def test_logout_exige_csrf(entrar, datos_cargados):
    c, csrf = entrar("analista")
    assert c.post("/api/auth/logout").status_code == 403
    assert c.post("/api/auth/logout", headers={"X-CSRF-Token": "falso"}).status_code == 403
    assert c.get("/api/inmuebles", params={"limit": 1}).status_code == 200  # la sesión sigue viva
    assert c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/inmuebles", params={"limit": 1}).status_code == 401


def test_sesion_revocada_no_sirve_con_cookie_copiada(entrar, cliente_nuevo, datos_cargados):
    c, csrf = entrar("analista")
    token = c.cookies.get("sesion")
    c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    otro = cliente_nuevo()
    otro.cookies.set("sesion", token)
    assert otro.get("/api/auth/yo").status_code == 401


def test_sesion_vencida_rechazada(entrar, fabrica, datos_cargados):
    c, _ = entrar("analista")
    assert c.get("/api/auth/yo").status_code == 200
    with fabrica() as db:
        db.execute(text("UPDATE sesiones SET expira_en=:t WHERE usuario_id="
                        "(SELECT id FROM usuarios WHERE username=:u)"),
                   {"t": datetime.now(timezone.utc) - timedelta(minutes=1), "u": USUARIOS["analista"]})
        db.commit()
    assert c.get("/api/auth/yo").status_code == 401
    assert c.get("/api/inmuebles").status_code == 401


def test_aceptar_aviso_guarda_fecha(entrar, fabrica, datos_cargados, sin_aviso):
    sin_aviso("tecnico")
    c, csrf = entrar("tecnico")
    assert c.post("/api/auth/aceptar-aviso").status_code == 403  # sin CSRF
    r = c.post("/api/auth/aceptar-aviso", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200
    with fabrica() as db:
        fecha = db.execute(text("SELECT aviso_aceptado_en FROM usuarios WHERE username=:u"),
                           {"u": USUARIOS["tecnico"]}).scalar()
    assert isinstance(fecha, datetime)
    assert abs(datetime.now(timezone.utc) - fecha) < timedelta(minutes=5)


# ---- Documentación ---------------------------------------------------------------------

def test_docs_y_openapi(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    assert c.get("/docs").status_code == 200
    r = c.get("/openapi.json")
    assert r.status_code == 200
    rutas = r.json()["paths"]
    for ruta, ops in rutas.items():
        for metodo, op in ops.items():
            desc = op.get("description", "").lower()
            assert "rol requerido" in desc, f"{metodo.upper()} {ruta} no indica el rol"
    assert "analista" in rutas["/api/inmuebles"]["get"]["description"].lower()
    assert "analista" in rutas["/api/plan"]["get"]["description"].lower()
    assert "administrador" in rutas["/api/resultados"]["get"]["description"].lower()
