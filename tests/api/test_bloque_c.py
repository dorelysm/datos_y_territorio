"""Pruebas del bloque C: usuarios, seguimiento, carga de datos y parámetros."""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

import pytest
from sqlalchemy import text

from tests.api.conftest import CLAVES, RAIZ, USUARIOS

CLAVE_NUEVA = "Clave-nueva-123456"
BASE = set(USUARIOS.values()) | {"admin_prueba"}


@pytest.fixture(autouse=True)
def limpiar(fabrica, datos_cargados):
    def _borrar():
        with fabrica() as db:
            db.execute(text("DELETE FROM seguimiento"))
            db.execute(text("DELETE FROM plan_prevencion"))
            db.execute(text("DELETE FROM parametros_historial"))
            db.execute(text("DELETE FROM parametros"))
            db.execute(text("DELETE FROM intentos_login"))
            db.execute(text("DELETE FROM bitacora"))
            db.execute(text("UPDATE usuarios SET activo=true, rol=CASE username WHEN 'u_administrador' THEN "
                            "'administrador' WHEN 'u_analista' THEN 'analista' ELSE 'tecnico' END "
                            "WHERE username IN ('u_administrador','u_analista','u_tecnico')"))
            extra = "(SELECT id FROM usuarios WHERE username NOT IN ('u_administrador','u_analista','u_tecnico'))"
            db.execute(text(f"DELETE FROM sesiones WHERE usuario_id IN {extra}"))
            db.execute(text("DELETE FROM usuarios WHERE username NOT IN ('u_administrador','u_analista','u_tecnico')"))
            db.commit()
    _borrar()
    yield
    _borrar()


def H(csrf):
    return {"X-CSRF-Token": csrf}


def _nuevo_usuario(adm, csrf, nombre="nuevo.usuario", rol="analista", clave=CLAVE_NUEVA):
    r = adm.post("/api/admin/usuarios", json={"username": nombre, "password": clave, "rol": rol}, headers=H(csrf))
    assert r.status_code == 201, r.text
    return r.json()


# ---- Usuarios --------------------------------------------------------------------------

def test_crear_y_listar_usuario(entrar):
    adm, csrf = entrar("administrador")
    u = _nuevo_usuario(adm, csrf)
    assert u["rol"] == "analista" and u["activo"] is True and "password_hash" not in u
    nombres = [x["username"] for x in adm.get("/api/admin/usuarios").json()]
    assert "nuevo.usuario" in nombres


def test_crear_duplicado_sin_distinguir_mayusculas(entrar):
    adm, csrf = entrar("administrador")
    _nuevo_usuario(adm, csrf, "Maria.Perez")
    r = adm.post("/api/admin/usuarios", json={"username": "maria.perez", "password": CLAVE_NUEVA, "rol": "tecnico"},
                 headers=H(csrf))
    assert r.status_code == 409


def test_crear_clave_corta_y_rol_invalido(entrar):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/usuarios", json={"username": "abc", "password": "corta1", "rol": "tecnico"}, headers=H(csrf))
    assert r.status_code == 422
    r = adm.post("/api/admin/usuarios", json={"username": "abc", "password": CLAVE_NUEVA, "rol": "dios"}, headers=H(csrf))
    assert r.status_code == 422


@pytest.mark.parametrize("rol", ["analista", "tecnico"])
def test_usuarios_prohibido_a_otros_roles(entrar, rol):
    c, csrf = entrar(rol)
    assert c.get("/api/admin/usuarios").status_code == 403
    assert c.post("/api/admin/usuarios", json={"username": "xyz", "password": CLAVE_NUEVA, "rol": "tecnico"},
                  headers=H(csrf)).status_code == 403
    assert c.patch("/api/admin/usuarios/1", json={"activo": False}, headers=H(csrf)).status_code == 403


def test_usuarios_anonimo_401(cliente_nuevo):
    c = cliente_nuevo()
    assert c.get("/api/admin/usuarios").status_code == 401
    assert c.post("/api/admin/usuarios", json={}).status_code == 401


def test_usuarios_exigen_csrf(entrar):
    adm, csrf = entrar("administrador")
    datos = {"username": "sin.csrf", "password": CLAVE_NUEVA, "rol": "tecnico"}
    assert adm.post("/api/admin/usuarios", json=datos).status_code == 403
    u = _nuevo_usuario(adm, csrf)
    assert adm.patch(f"/api/admin/usuarios/{u['id']}", json={"rol": "tecnico"}).status_code == 403


def test_patch_rol_activo_password(entrar, cliente_nuevo):
    adm, csrf = entrar("administrador")
    u = _nuevo_usuario(adm, csrf)
    r = adm.patch(f"/api/admin/usuarios/{u['id']}", json={"rol": "tecnico"}, headers=H(csrf))
    assert r.status_code == 200 and r.json()["rol"] == "tecnico"
    r = adm.patch(f"/api/admin/usuarios/{u['id']}", json={"password": CLAVE_NUEVA + "x"}, headers=H(csrf))
    assert r.status_code == 200
    c = cliente_nuevo()
    ok = c.post("/api/auth/login", json={"username": "nuevo.usuario", "password": CLAVE_NUEVA + "x"})
    assert ok.status_code == 200
    assert adm.patch(f"/api/admin/usuarios/{u['id']}", json={"password": "corta"}, headers=H(csrf)).status_code == 422
    assert adm.patch(f"/api/admin/usuarios/{u['id']}", json={}, headers=H(csrf)).status_code == 422
    assert adm.patch("/api/admin/usuarios/999999", json={"activo": False}, headers=H(csrf)).status_code == 404


def test_autodesactivar_y_autodegradar_409(entrar, fabrica):
    adm, csrf = entrar("administrador")
    with fabrica() as db:
        mi_id = db.execute(text("SELECT id FROM usuarios WHERE username='u_administrador'")).scalar()
    assert adm.patch(f"/api/admin/usuarios/{mi_id}", json={"activo": False}, headers=H(csrf)).status_code == 409
    assert adm.patch(f"/api/admin/usuarios/{mi_id}", json={"rol": "analista"}, headers=H(csrf)).status_code == 409
    assert adm.get("/api/admin/usuarios").status_code == 200  # sigue siendo administrador activo


def test_ultimo_administrador_activo_protegido(entrar, fabrica, cliente_nuevo):
    """Con dos administradores se puede desactivar al otro; luego el que queda no puede quitarse a sí mismo."""
    adm, csrf = entrar("administrador")
    otro = _nuevo_usuario(adm, csrf, "segundo.admin", rol="administrador")
    assert adm.patch(f"/api/admin/usuarios/{otro['id']}", json={"activo": False}, headers=H(csrf)).status_code == 200
    with fabrica() as db:
        mi_id = db.execute(text("SELECT id FROM usuarios WHERE username='u_administrador'")).scalar()
    assert adm.patch(f"/api/admin/usuarios/{mi_id}", json={"activo": False}, headers=H(csrf)).status_code == 409
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM usuarios WHERE rol='administrador' AND activo")).scalar() == 1


def test_desactivar_revoca_sesion_y_login(entrar, cliente_nuevo):
    adm, csrf = entrar("administrador")
    u = _nuevo_usuario(adm, csrf, "victima.uno")
    c = cliente_nuevo()
    assert c.post("/api/auth/login", json={"username": "victima.uno", "password": CLAVE_NUEVA}).status_code == 200
    assert c.get("/api/auth/yo").status_code == 200
    assert adm.patch(f"/api/admin/usuarios/{u['id']}", json={"activo": False}, headers=H(csrf)).status_code == 200
    assert c.get("/api/auth/yo").status_code == 401
    assert cliente_nuevo().post("/api/auth/login", json={"username": "victima.uno", "password": CLAVE_NUEVA}
                                ).status_code == 401


def test_reiniciar_clave_revoca_sesiones(entrar, cliente_nuevo):
    adm, csrf = entrar("administrador")
    u = _nuevo_usuario(adm, csrf, "victima.dos")
    c = cliente_nuevo()
    assert c.post("/api/auth/login", json={"username": "victima.dos", "password": CLAVE_NUEVA}).status_code == 200
    assert adm.patch(f"/api/admin/usuarios/{u['id']}", json={"password": "Otra-clave-1234"}, headers=H(csrf)
                     ).status_code == 200
    assert c.get("/api/auth/yo").status_code == 401
    assert cliente_nuevo().post("/api/auth/login", json={"username": "victima.dos", "password": CLAVE_NUEVA}
                                ).status_code == 401


def test_acciones_de_usuarios_en_bitacora(entrar):
    adm, csrf = entrar("administrador")
    u = _nuevo_usuario(adm, csrf, "bitacora.uno")
    adm.patch(f"/api/admin/usuarios/{u['id']}", json={"rol": "tecnico"}, headers=H(csrf))
    acciones = {e["accion"]: e for e in adm.get("/api/admin/bitacora").json()["items"]}
    assert acciones["usuario_crear"]["objeto"] == "bitacora.uno" and acciones["usuario_crear"]["usuario_id"]
    assert acciones["usuario_modificar"]["objeto"] == "bitacora.uno"


# ---- Seguimiento -----------------------------------------------------------------------

@pytest.fixture
def inmuebles_dos_zonas(fabrica):
    with fabrica() as db:
        filas = db.execute(text("SELECT DISTINCT ON (id_zona) id_inmueble, id_zona FROM inmuebles "
                                "WHERE id_zona IS NOT NULL ORDER BY id_zona, id_inmueble LIMIT 2")).all()
    assert len(filas) == 2
    return filas


def _insertar_plan(fabrica, filas):
    with fabrica() as db:
        for orden, (id_zona, medida) in enumerate(filas, 1):
            db.execute(text("INSERT INTO plan_prevencion (orden, id_zona, medida) VALUES (:o,:z,:m)"),
                       {"o": orden, "z": id_zona, "m": medida})
        db.commit()


@pytest.mark.parametrize("rol", ["analista", "administrador"])
def test_seguimiento_historial_completo(entrar, rol, inmuebles_dos_zonas):
    c, csrf = entrar(rol)
    ident = inmuebles_dos_zonas[0][0]
    ruta = f"/api/inmuebles/{ident}/seguimiento"
    assert c.get(ruta).json() == {"id_inmueble": ident, "estado_actual": None, "historial": []}
    estados = ["identificado", "visitado", "en intervención", "resuelto"]
    for e in estados:
        r = c.post(ruta, json={"estado": e, "nota": "nota " + e}, headers=H(csrf))
        assert r.status_code == 201, r.text
    j = c.get(ruta).json()
    assert j["estado_actual"] == "resuelto"
    assert [x["estado"] for x in reversed(j["historial"])] == estados
    assert all(x["fecha"] and x["usuario_id"] for x in j["historial"])


def test_seguimiento_validaciones(entrar, inmuebles_dos_zonas):
    c, csrf = entrar("analista")
    ruta = f"/api/inmuebles/{inmuebles_dos_zonas[0][0]}/seguimiento"
    assert c.post(ruta, json={"estado": "inventado"}, headers=H(csrf)).status_code == 422
    assert c.post(ruta, json={"estado": "visitado", "nota": "x" * 501}, headers=H(csrf)).status_code == 422
    assert c.post(ruta, json={"estado": "visitado", "nota": "x" * 500}, headers=H(csrf)).status_code == 201
    assert c.post(ruta, json={"estado": "visitado"}).status_code == 403  # sin CSRF
    assert c.post("/api/inmuebles/NO-EXISTE/seguimiento", json={"estado": "visitado"}, headers=H(csrf)
                  ).status_code == 404
    assert c.get("/api/inmuebles/NO-EXISTE/seguimiento").status_code == 404


def test_seguimiento_tecnico_403_y_anonimo_401(entrar, cliente_nuevo, inmuebles_dos_zonas):
    ident = inmuebles_dos_zonas[0][0]
    c, csrf = entrar("tecnico")
    assert c.get(f"/api/inmuebles/{ident}/seguimiento").status_code == 403
    assert c.post(f"/api/inmuebles/{ident}/seguimiento", json={"estado": "visitado"}, headers=H(csrf)
                  ).status_code == 403
    assert cliente_nuevo().get(f"/api/inmuebles/{ident}/seguimiento").status_code == 401


def test_pendiente_concepto_409_sin_plan_y_200_422_con_plan(entrar, fabrica, inmuebles_dos_zonas):
    c, csrf = entrar("analista")
    (inm_a, zona_a), (inm_b, zona_b) = inmuebles_dos_zonas
    cuerpo = {"estado": "pendiente de concepto técnico"}
    assert c.post(f"/api/inmuebles/{inm_a}/seguimiento", json=cuerpo, headers=H(csrf)).status_code == 409
    _insertar_plan(fabrica, [(zona_a, "Reubicación de familias"), (zona_b, "Limpieza de cauce")])
    r = c.post(f"/api/inmuebles/{inm_a}/seguimiento", json=cuerpo, headers=H(csrf))
    assert r.status_code == 201
    assert c.get(f"/api/inmuebles/{inm_a}/seguimiento").json()["estado_actual"] == "pendiente de concepto técnico"
    assert c.post(f"/api/inmuebles/{inm_b}/seguimiento", json=cuerpo, headers=H(csrf)).status_code == 422


# ---- Carga de datos --------------------------------------------------------------------

def _hashes_raw():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((RAIZ / "data" / "raw").iterdir())
            if p.is_file()}


def _subir(c, csrf, nombre, contenido, tipo="text/csv"):
    return c.post("/api/admin/datos", files=[("archivos", (nombre, contenido, tipo))], headers=H(csrf))


def test_datos_nombre_incorrecto_422(entrar):
    adm, csrf = entrar("administrador")
    r = _subir(adm, csrf, "otro.csv", b"a,b\n1,2\n")
    assert r.status_code == 422 and "otro.csv" in r.json()["detail"]


def test_datos_exceso_de_tamano_413(entrar):
    adm, csrf = entrar("administrador")
    r = _subir(adm, csrf, "inmuebles.csv", b"a" * (20 * 1024 * 1024 + 10))
    assert r.status_code == 413


def test_datos_columna_faltante_422(entrar):
    adm, csrf = entrar("administrador")
    original = (RAIZ / "data" / "raw" / "hogares.csv").read_text(encoding="utf-8")
    filas = list(csv.reader(io.StringIO(original)))
    i = filas[0].index("tenencia")
    sal = io.StringIO()
    csv.writer(sal, lineterminator="\n").writerows([f[:i] + f[i + 1:] for f in filas])
    r = _subir(adm, csrf, "hogares.csv", sal.getvalue().encode())
    assert r.status_code == 422
    assert "hogares.csv" in r.json()["detail"] and "tenencia" in r.json()["detail"]


def test_datos_no_admin_403(entrar):
    for rol in ("analista", "tecnico"):
        c, csrf = entrar(rol)
        assert _subir(c, csrf, "hogares.csv", b"x").status_code == 403


def test_datos_validos_actualiza_version_sin_tocar_raw(entrar, fabrica, monkeypatch):
    llamadas = []
    monkeypatch.setattr("api.rutas.datos.recalcular", lambda motivo: llamadas.append(motivo) or False)
    antes = _hashes_raw()
    adm, csrf = entrar("administrador")
    r = _subir(adm, csrf, "hogares.csv", (RAIZ / "data" / "raw" / "hogares.csv").read_bytes())
    assert r.status_code == 200, r.text
    assert r.json()["archivos"] == ["hogares.csv"]
    assert llamadas, "no se llamó al recálculo"
    assert _hashes_raw() == antes
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM inmuebles")).scalar() == 910
        assert db.execute(text("SELECT count(*) FROM hogares")).scalar() == 1220
        v = db.execute(text("SELECT v.usuario_id, v.detalle, u.username FROM versiones_datos v "
                            "JOIN usuarios u ON u.id=v.usuario_id ORDER BY v.id DESC LIMIT 1")).one()
        assert v.username == "u_administrador"
        assert v.detalle["archivos"] == ["hogares.csv"]
        assert db.execute(text("SELECT count(*) FROM bitacora WHERE accion='carga_datos'")).scalar() == 1


def test_datos_exigen_csrf(entrar):
    adm, _ = entrar("administrador")
    r = adm.post("/api/admin/datos", files=[("archivos", ("hogares.csv", b"x", "text/csv"))])
    assert r.status_code == 403


# ---- Parámetros ------------------------------------------------------------------------

def test_parametros_defectos(entrar):
    adm, _ = entrar("administrador")
    j = adm.get("/api/admin/parametros").json()
    assert j["pesos"] == {"w1": 0.7, "w2": 0.3}
    assert j["umbrales_nivel"] == {"medio": 20.0, "alto": 35.0, "critico": 50.0}
    assert j["umbrales_lluvia"]


def test_parametros_cambio_escribe_historial_y_recalcula(entrar, fabrica, monkeypatch):
    llamadas = []
    monkeypatch.setattr("api.rutas.parametros.recalcular", lambda motivo: llamadas.append(motivo) or False)
    adm, csrf = entrar("administrador")
    zona = next(iter(adm.get("/api/admin/parametros").json()["umbrales_lluvia"]))
    cuerpo = {"pesos": {"w1": 0.6, "w2": 0.4}, "umbrales_nivel": {"medio": 10, "alto": 30, "critico": 60},
              "umbrales_lluvia": {zona: 12.5}}
    r = adm.put("/api/admin/parametros", json=cuerpo, headers=H(csrf))
    assert r.status_code == 200, r.text
    assert r.json()["pesos"] == {"w1": 0.6, "w2": 0.4} and r.json()["umbrales_lluvia"][zona] == 12.5
    with fabrica() as db:
        filas = db.execute(text("SELECT clave, valor_anterior, valor_nuevo, usuario_id, fecha "
                                "FROM parametros_historial ORDER BY clave")).all()
    assert [f.clave for f in filas] == ["pesos", "umbrales_lluvia", "umbrales_nivel"]
    pesos = next(f for f in filas if f.clave == "pesos")
    assert pesos.valor_anterior == {"w1": 0.7, "w2": 0.3} and pesos.valor_nuevo == {"w1": 0.6, "w2": 0.4}
    assert all(f.usuario_id and f.fecha for f in filas)
    assert len(llamadas) == 1
    # mismo cambio otra vez: sin historial nuevo ni recálculo
    adm.put("/api/admin/parametros", json={"pesos": {"w1": 0.6, "w2": 0.4}}, headers=H(csrf))
    with fabrica() as db:
        assert db.execute(text("SELECT count(*) FROM parametros_historial")).scalar() == 3
    assert len(llamadas) == 1


def test_gancho_recalculo_es_el_de_api_recalculo(entrar):
    """Los módulos deben usar api.recalculo.recalcular; si importan el nombre, parchear el módulo no sirve."""
    import api.recalculo as rec
    import api.rutas.datos as d
    import api.rutas.parametros as p
    assert d.recalcular is rec.recalcular and p.recalcular is rec.recalcular


@pytest.mark.parametrize("cuerpo", [
    {"pesos": {"w1": 0.75, "w2": 0.25}},
    {"pesos": {"w1": 0.5, "w2": 0.4}},
    {"umbrales_nivel": {"medio": 30, "alto": 20, "critico": 50}},
    {"umbrales_nivel": {"medio": 20, "alto": 20, "critico": 50}},
    {"umbrales_lluvia": {"ZZ-99": 10}},
    {"umbrales_lluvia": {"x": -1}},
    {},
])
def test_parametros_invalidos_422(entrar, cuerpo):
    adm, csrf = entrar("administrador")
    assert adm.put("/api/admin/parametros", json=cuerpo, headers=H(csrf)).status_code == 422


def test_parametros_no_admin_y_csrf(entrar, cliente_nuevo):
    for rol in ("analista", "tecnico"):
        c, csrf = entrar(rol)
        assert c.get("/api/admin/parametros").status_code == 403
        assert c.put("/api/admin/parametros", json={"pesos": {"w1": 0.6, "w2": 0.4}}, headers=H(csrf)
                     ).status_code == 403
    assert cliente_nuevo().get("/api/admin/parametros").status_code == 401
    adm, _ = entrar("administrador")
    assert adm.put("/api/admin/parametros", json={"pesos": {"w1": 0.6, "w2": 0.4}}).status_code == 403


# ---- OpenAPI ---------------------------------------------------------------------------

def test_openapi_bloque_c_indica_rol(cliente_nuevo):
    rutas = cliente_nuevo().get("/openapi.json").json()["paths"]
    c = ["/api/admin/usuarios", "/api/admin/usuarios/{id_usuario}", "/api/inmuebles/{id_inmueble}/seguimiento",
         "/api/admin/datos", "/api/admin/parametros"]
    assert set(c) <= set(rutas)
    for r in c:
        for op in rutas[r].values():
            assert "rol requerido" in op["description"].lower(), r
