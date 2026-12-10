"""Pruebas de la ronda de correcciones de F3: proxy, usuarios, cifrado, configuración, carga y mantenimiento."""
from __future__ import annotations

import csv
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.requests import Request

from api.config import ConfigError, Settings
from tests.api.conftest import CLAVES, PROCESADOS, RAIZ, USUARIOS

PROTEGIDOS = ("consultas_direccion", "intentos_login", "bitacora", "resultados_riesgo", "plan_prevencion",
              "parametros_historial", "parametros")


@pytest.fixture(autouse=True)
def limpiar(fabrica, datos_cargados):
    def _borrar():
        with fabrica() as db:
            for t in PROTEGIDOS:
                db.execute(text(f"DELETE FROM {t}"))
            db.execute(text("DELETE FROM sesiones WHERE usuario_id IN (SELECT id FROM usuarios WHERE username "
                            "NOT IN ('u_administrador','u_analista','u_tecnico'))"))
            db.execute(text("DELETE FROM usuarios WHERE username NOT IN ('u_administrador','u_analista','u_tecnico')"))
            db.commit()
    _borrar()
    yield
    _borrar()


@pytest.fixture
def crear_cliente(settings, datos_cargados):
    """crear_cliente(**cambios) -> TestClient de una app con esos ajustes (p. ej. TRUST_PROXY=True)."""
    from api.main import create_app
    abiertos = []

    def _crear(**cambios):
        app = create_app(settings.model_copy(update=cambios), crear_en_arranque=False)
        c = TestClient(app)
        abiertos.append((c, app))
        return c
    yield _crear
    for c, app in abiertos:
        c.close()
        app.state.motor.dispose()


def _peticion(headers: dict[str, str], host: str | None = "10.0.0.1") -> Request:
    scope = {"type": "http", "method": "GET", "path": "/", "query_string": b"",
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
             "client": (host, 1234) if host else None}
    return Request(scope)


def _login(c, usuario, clave, **kw):
    return c.post("/api/auth/login", json={"username": usuario, "password": clave}, **kw)


# ---- ip_cliente ------------------------------------------------------------------------

def test_ip_cliente_sin_proxy_ignora_cabeceras(settings):
    from api.seguridad import ip_cliente
    req = _peticion({"X-Forwarded-For": "1.1.1.1", "X-Real-IP": "2.2.2.2"})
    assert ip_cliente(req, settings.model_copy(update={"TRUST_PROXY": False})) == "10.0.0.1"


def test_ip_cliente_salto_derecho_real_ip_y_saltos(settings):
    from api.seguridad import ip_cliente
    s1 = settings.model_copy(update={"TRUST_PROXY": True, "TRUSTED_PROXY_HOPS": 1})
    s2 = settings.model_copy(update={"TRUST_PROXY": True, "TRUSTED_PROXY_HOPS": 2})
    s3 = settings.model_copy(update={"TRUST_PROXY": True, "TRUSTED_PROXY_HOPS": 3})
    xff = {"X-Forwarded-For": "6.6.6.6, 7.7.7.7, 8.8.8.8"}
    assert ip_cliente(_peticion(xff), s1) == "8.8.8.8"
    assert ip_cliente(_peticion(xff), s2) == "7.7.7.7"
    assert ip_cliente(_peticion(xff), s3) == "6.6.6.6"
    assert ip_cliente(_peticion({"X-Forwarded-For": "8.8.8.8"}), s2) == "10.0.0.1"  # pocos saltos
    assert ip_cliente(_peticion({}), s1) == "10.0.0.1"
    assert ip_cliente(_peticion({"X-Real-IP": "9.9.9.9", **xff}), s1) == "9.9.9.9"


def test_xff_izquierdo_falso_no_reinicia_limite_de_consultas(crear_cliente):
    c = crear_cliente(TRUST_PROXY=True)
    for i in range(20):
        r = c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"},
                  headers={"X-Forwarded-For": f"66.66.66.{i}, 7.7.7.7"})
        assert r.status_code == 200
    r = c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"},
              headers={"X-Forwarded-For": "66.66.66.99, 7.7.7.7"})
    assert r.status_code == 429


def test_xff_izquierdo_falso_no_reinicia_bloqueo_de_login(crear_cliente):
    c = crear_cliente(TRUST_PROXY=True)
    for i in range(5):
        assert _login(c, USUARIOS["analista"], "mala", headers={"X-Forwarded-For": f"66.66.66.{i}, 7.7.7.7"}
                      ).status_code == 401
    r = _login(c, USUARIOS["analista"], CLAVES["analista"], headers={"X-Forwarded-For": "55.5.5.5, 7.7.7.7"})
    assert r.status_code == 429


def test_real_ip_distingue_clientes(crear_cliente):
    c = crear_cliente(TRUST_PROXY=True)
    for _ in range(5):
        _login(c, USUARIOS["analista"], "mala", headers={"X-Real-IP": "3.3.3.3"})
    assert _login(c, USUARIOS["analista"], CLAVES["analista"], headers={"X-Real-IP": "3.3.3.3"}).status_code == 429
    assert _login(c, USUARIOS["analista"], CLAVES["analista"], headers={"X-Real-IP": "4.4.4.4"}).status_code == 200


# ---- Mayúsculas en usuario y tope por usuario ------------------------------------------

def test_login_no_distingue_mayusculas(cliente_nuevo):
    r = _login(cliente_nuevo(), USUARIOS["analista"].upper(), CLAVES["analista"])
    assert r.status_code == 200 and r.json()["usuario"]["username"] == USUARIOS["analista"]


def test_bloqueo_compartido_entre_variantes_de_mayusculas(cliente_nuevo):
    c = cliente_nuevo()
    for nombre in ("U_ANALISTA", "u_analista", "U_Analista", "u_ANALISTA", "U_analista"):
        assert _login(c, nombre, "mala").status_code == 401
    assert _login(c, "u_analista", CLAVES["analista"]).status_code == 429


def test_crear_usuario_duplicado_distinto_caso_409(entrar):
    adm, csrf = entrar("administrador")
    h = {"X-CSRF-Token": csrf}
    r = adm.post("/api/admin/usuarios", json={"username": "analista2", "password": "Clave-larga-1234", "rol": "analista"}, headers=h)
    assert r.status_code == 201
    r = adm.post("/api/admin/usuarios", json={"username": "Analista2", "password": "Clave-larga-1234", "rol": "analista"}, headers=h)
    assert r.status_code == 409


def test_tope_por_usuario_desde_ips_distintas(crear_cliente):
    c = crear_cliente(TRUST_PROXY=True)
    for i in range(20):
        assert _login(c, USUARIOS["tecnico"], "mala", headers={"X-Real-IP": f"10.1.0.{i}"}).status_code == 401
    r = _login(c, USUARIOS["tecnico"], CLAVES["tecnico"], headers={"X-Real-IP": "10.1.0.200"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert _login(c, USUARIOS["analista"], CLAVES["analista"], headers={"X-Real-IP": "10.1.0.200"}).status_code == 200


# ---- poblacion_inmueble cifrada --------------------------------------------------------

def test_poblacion_cifrada_en_base(fabrica, settings):
    with (PROCESADOS / "inmuebles_limpios.csv").open(encoding="utf-8", newline="") as f:
        orig = next(r for r in csv.DictReader(f) if r["menores_5"].strip() and r["adultos_mayores"].strip()
                    and r["personas_discapacidad"].strip())
    with fabrica() as db:
        cols = {r[0] for r in db.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name='poblacion_inmueble'"))}
        fila = db.execute(text("SELECT menores_5_cifrado, adultos_mayores_cifrado, personas_discapacidad_cifrado "
                               "FROM poblacion_inmueble WHERE id_inmueble=:i"), {"i": orig["id_inmueble"]}).one()
    assert not ({"menores_5", "adultos_mayores", "personas_discapacidad"} & cols)
    assert {"menores_5_cifrado", "adultos_mayores_cifrado", "personas_discapacidad_cifrado"} <= cols
    fernet = Fernet(settings.DATA_ENCRYPTION_KEY.encode())
    for dato, campo in zip(fila, ("menores_5", "adultos_mayores", "personas_discapacidad")):
        assert isinstance(bytes(dato), bytes) and bytes(dato) != orig[campo].encode()
        assert fernet.decrypt(bytes(dato)).decode() == str(int(float(orig[campo])))


def test_detalle_devuelve_poblacion_descifrada(entrar):
    with (PROCESADOS / "inmuebles_limpios.csv").open(encoding="utf-8", newline="") as f:
        orig = next(r for r in csv.DictReader(f) if r["menores_5"].strip() and r["adultos_mayores"].strip()
                    and r["personas_discapacidad"].strip() and r["num_personas"].strip())
    c, _ = entrar("analista")
    pob = c.get(f"/api/inmuebles/{orig['id_inmueble']}").json()["poblacion"]
    for campo in ("menores_5", "adultos_mayores", "personas_discapacidad", "num_personas"):
        assert pob[campo] == int(float(orig[campo])), campo


# ---- Configuración de producción y fallos de descifrado --------------------------------

def _prod(**extra):
    base = dict(ENTORNO="prod", SECRET_KEY=secrets.token_urlsafe(48), ADMIN_PASSWORD="Clave-admin-larga-1",
                DATABASE_URL="postgresql+psycopg://u:p@db.interno/territorio",
                DATA_ENCRYPTION_KEY=Fernet.generate_key().decode())
    return Settings(**{**base, **extra})


def test_prod_valida_es_aceptada():
    assert _prod().es_prod


def test_prod_clave_fernet_invalida_rechazada():
    with pytest.raises((ConfigError, ValueError)):
        _prod(DATA_ENCRYPTION_KEY="esto-no-es-una-clave-fernet")


def test_prod_cors_localhost_rechazado():
    for origen in ("http://localhost:3000", "https://app.ejemplo.com,http://127.0.0.1:5173"):
        with pytest.raises(ConfigError, match="CORS"):
            _prod(CORS_ORIGINS=origen)
    assert _prod(CORS_ORIGINS="https://app.ejemplo.com").origenes_cors == ["https://app.ejemplo.com"]


def test_fallo_de_descifrado_da_503_generico(entrar, app, settings):
    from api.seguridad import get_fernet
    otra = Fernet(Fernet.generate_key())
    app.dependency_overrides[get_fernet] = lambda: otra
    try:
        c, _ = entrar("analista")
        ident = c.get("/api/inmuebles", params={"limit": 1}).json()["items"][0]["id_inmueble"]
        r = c.get(f"/api/inmuebles/{ident}")
    finally:
        app.dependency_overrides.pop(get_fernet, None)
    assert r.status_code == 503
    cuerpo = r.text
    assert settings.DATA_ENCRYPTION_KEY not in cuerpo and "DATA_ENCRYPTION_KEY" not in cuerpo
    assert "Fernet" not in cuerpo and "Traceback" not in cuerpo
    assert "configuración" in r.json()["detail"]


# ---- Middleware de carga ---------------------------------------------------------------

def test_carga_sin_content_length_411(entrar):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/datos", content=iter([b"abc", b"def"]), headers={"X-CSRF-Token": csrf})
    assert r.status_code == 411


def test_carga_content_length_enorme_413(entrar):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/datos", content=b"x",
                 headers={"X-CSRF-Token": csrf, "Content-Length": str(151 * 1024 * 1024)})
    assert r.status_code == 413


def test_carga_ocho_archivos_rechazada(entrar):
    adm, csrf = entrar("administrador")
    files = [("archivos", ("hogares.csv", b"x", "text/csv")) for _ in range(8)]
    r = adm.post("/api/admin/datos", files=files, headers={"X-CSRF-Token": csrf})
    assert r.status_code in (413, 422)
    if r.status_code == 422:
        assert "Máximo" in r.json()["detail"]


# ---- Bitácora de direcciones -----------------------------------------------------------

def test_bitacora_direccion_sin_texto_crudo_y_con_huella(cliente_nuevo, fabrica):
    with fabrica() as db:
        id_inm, direccion, barrio = db.execute(text(
            "SELECT id_inmueble, direccion_aprox, barrio FROM inmuebles WHERE direccion_aprox IS NOT NULL "
            "ORDER BY id_inmueble LIMIT 1")).one()
    c = cliente_nuevo()
    basura = "zzzqqq secreto privado"
    barrio_txt = f"Carrera 9999 # 99-99 {barrio}"
    for q in (direccion, barrio_txt, basura):
        assert c.get("/api/publico/consulta", params={"direccion": q}).status_code == 200
    with fabrica() as db:
        filas = db.execute(text("SELECT objeto, detalle, ip FROM bitacora WHERE accion='consulta_direccion' "
                                "ORDER BY id")).all()
    assert len(filas) == 3
    for f, q in zip(filas, (direccion, barrio_txt, basura)):
        assert q.lower() not in (f.objeto or "").lower() and q.lower() not in (f.detalle or "").lower()
        assert re.search(r"huella=[0-9a-f]{64}", f.detalle)
    assert filas[0].objeto.startswith("INM-")  # destino resuelto: el inmueble
    assert filas[1].objeto == barrio
    assert filas[2].objeto == "ninguno"
    assert len({re.search(r"huella=(\w+)", f.detalle).group(1) for f in filas}) == 3


# ---- purgar ----------------------------------------------------------------------------

def test_purgar_limpia_estado_temporal(fabrica):
    from api.bitacora import purgar
    ahora = datetime.now(timezone.utc)
    with fabrica() as db:
        uid = db.execute(text("SELECT id FROM usuarios WHERE username='u_tecnico'")).scalar()
        for horas, ip in ((3, "vieja"), (0.2, "nueva")):
            db.execute(text("INSERT INTO consultas_direccion (ip, fecha) VALUES (:i,:f)"),
                       {"i": ip, "f": ahora - timedelta(hours=horas)})
        for horas, ip in ((48, "vieja"), (1, "nueva")):
            db.execute(text("INSERT INTO intentos_login (username, ip, fecha) VALUES ('x',:i,:f)"),
                       {"i": ip, "f": ahora - timedelta(hours=horas)})
        for tok, delta in (("t_vencida", -1), ("t_vigente", 5)):
            db.execute(text("INSERT INTO sesiones (token_hash, csrf_token, usuario_id, creada_en, expira_en, revocada) "
                            "VALUES (:t,'c',:u,:n,:e,false)"),
                       {"t": tok, "u": uid, "n": ahora, "e": ahora + timedelta(hours=delta)})
        db.commit()
    purgar(fabrica)
    with fabrica() as db:
        assert [r[0] for r in db.execute(text("SELECT ip FROM consultas_direccion"))] == ["nueva"]
        assert [r[0] for r in db.execute(text("SELECT ip FROM intentos_login"))] == ["nueva"]
        toks = {r[0] for r in db.execute(text("SELECT token_hash FROM sesiones WHERE token_hash LIKE 't\\_%'"))}
        db.execute(text("DELETE FROM sesiones WHERE token_hash LIKE 't\\_%'"))
        db.commit()
    assert toks == {"t_vigente"}


# ---- recalculo.ejecutar ----------------------------------------------------------------

def test_gancho_que_falla_no_rompe_el_put(entrar, monkeypatch, caplog):
    def malo(motivo):
        raise RuntimeError("boom")
    monkeypatch.setattr("api.recalculo.recalcular", malo)
    adm, csrf = entrar("administrador")
    with caplog.at_level(logging.ERROR):
        r = adm.put("/api/admin/parametros", json={"pesos": {"w1": 0.6, "w2": 0.4}}, headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200 and r.json()["pesos"] == {"w1": 0.6, "w2": 0.4}
    assert any("Falló el recálculo" in m for m in caplog.messages)


# ---- Costos, desactualizado y orden ----------------------------------------------------

def test_costos_cargados(fabrica):
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM costos")).scalar() == 8


def test_resultados_ordenados_por_posicion_e_id(entrar, fabrica):
    with fabrica() as db:
        for ident, pos in (("INM-00003", 1), ("INM-00001", 1), ("INM-00002", 1), ("INM-00004", 0)):
            db.execute(text("INSERT INTO resultados_riesgo (id_inmueble, puntaje, posicion) VALUES (:i, 1.0, :p)"),
                       {"i": ident, "p": pos})
        db.commit()
    c, _ = entrar("analista")
    r = c.get("/api/resultados")
    assert r.status_code == 200
    assert [x["id_inmueble"] for x in r.json()] == ["INM-00004", "INM-00001", "INM-00002", "INM-00003"]


def test_carga_deja_resultados_y_plan_desactualizados(entrar, fabrica):
    with fabrica() as db:
        db.execute(text("INSERT INTO resultados_riesgo (id_inmueble, puntaje, posicion) VALUES ('INM-00001', 1.0, 1)"))
        db.execute(text("INSERT INTO plan_prevencion (orden, id_zona, medida) VALUES (1, 'ZI-01', 'x')"))
        db.commit()
    c, csrf = entrar("administrador")
    assert c.get("/api/resultados").status_code == 200 and c.get("/api/plan").status_code == 200
    r = c.post("/api/admin/datos", headers={"X-CSRF-Token": csrf},
               files=[("archivos", ("hogares.csv", (RAIZ / "data" / "raw" / "hogares.csv").read_bytes(), "text/csv"))])
    assert r.status_code == 200, r.text
    for ruta in ("/api/resultados", "/api/plan"):
        r = c.get(ruta)
        assert r.status_code == 409 and "desactualizad" in r.json()["detail"].lower(), ruta
