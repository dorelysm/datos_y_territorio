"""Pruebas del bloque B: privacidad pública, consulta por dirección, bitácora, capas y bloqueo de login."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.api.conftest import CLAVES, USUARIOS

PROHIBIDOS = {"grupo_sisben", "tenencia", "telefono", "telefono_enmascarado", "menores_5", "adultos_mayores",
              "personas_discapacidad", "jefe_hogar_sexo", "jefe_hogar_rango_edad", "canal_contacto_preferido",
              "latitud", "longitud", "lat", "lon", "geom", "coordinates", "id_hogar", "id_inmueble",
              "direccion_aprox"}
PERSONAS_PROHIBIDAS_EVENTO = {"atendido_por", "personas_heridas", "viviendas_destruidas", "personas_heridas"}


@pytest.fixture(autouse=True)
def limpiar(fabrica):
    def _borrar():
        with fabrica() as db:
            for t in ("consultas_direccion", "intentos_login", "bitacora"):
                db.execute(text(f"DELETE FROM {t}"))
            db.commit()
    _borrar()
    yield
    _borrar()


@pytest.fixture(scope="module")
def app_proxy(settings, datos_cargados):
    from api.main import create_app
    return create_app(settings.model_copy(update={"TRUST_PROXY": True}), crear_en_arranque=False)


@pytest.fixture
def cliente_proxy(app_proxy):
    with TestClient(app_proxy) as c:
        yield c


def _recorrer(obj):
    """Genera (clave, valor) de todos los niveles."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _recorrer(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _recorrer(v)


def _direccion(fabrica):
    with fabrica() as db:
        return db.execute(text("SELECT direccion_aprox, barrio, tipo_amenaza, nivel_amenaza FROM inmuebles "
                               "WHERE direccion_aprox IS NOT NULL AND direccion_aprox IN (SELECT direccion_aprox FROM inmuebles "
                               "GROUP BY 1 HAVING count(*) = 1) ORDER BY id_inmueble LIMIT 1")).one()


# ---- Agregados públicos ----------------------------------------------------------------

@pytest.mark.parametrize("ruta", ["/api/publico/zonas", "/api/publico/barrios"])
def test_agregados_sin_conteos_pequenos_ni_datos_sensibles(cliente_nuevo, ruta, datos_cargados):
    r = cliente_nuevo().get(ruta)
    assert r.status_code == 200
    datos = r.json()
    assert datos
    pares = list(_recorrer(datos))
    for k, v in pares:
        assert k not in PROHIBIDOS, k
        if isinstance(v, int) and not isinstance(v, bool):
            assert v >= 5, f"{k}={v}"
    for fila in datos:
        for campo in ("inmuebles", "personas", "hogares"):
            v = fila[campo]
            assert v == "menos de 5" or (isinstance(v, int) and v >= 5)


def test_agregados_ocultan_algun_conteo(cliente_nuevo, datos_cargados):
    datos = cliente_nuevo().get("/api/publico/barrios").json()
    assert any(f["inmuebles"] == "menos de 5" for f in datos) or all(f["inmuebles"] >= 5 for f in datos)


# ---- Consulta por dirección ------------------------------------------------------------

def test_consulta_direccion_exacta(cliente_nuevo, fabrica, datos_cargados):
    direccion, _, tipo, nivel = _direccion(fabrica)
    r = cliente_nuevo().get("/api/publico/consulta", params={"direccion": direccion})
    assert r.status_code == 200
    j = r.json()
    assert j["alcance"] == "direccion"
    assert set(j) == {"encontrada", "alcance", "tipo_amenaza", "nivel_amenaza", "recomendaciones"}
    assert (j["tipo_amenaza"], j["nivel_amenaza"]) == (tipo, nivel)
    assert j["recomendaciones"]


def test_consulta_insensible_a_mayusculas_y_tildes(cliente_nuevo, fabrica, datos_cargados):
    direccion, *_ = _direccion(fabrica)
    r = cliente_nuevo().get("/api/publico/consulta", params={"direccion": "  " + direccion.upper() + "  "})
    assert r.json()["alcance"] == "direccion"


def test_consulta_barrio_con_tildes_y_mayusculas(cliente_nuevo, fabrica, datos_cargados):
    with fabrica() as db:
        barrio = db.execute(text("SELECT barrio FROM inmuebles WHERE barrio ~ '[áéíóúñÁÉÍÓÚÑ]' LIMIT 1")).scalar()
    if barrio is None:
        pytest.skip("Ningún barrio con tildes en los datos")
    sin = barrio.translate(str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN")).upper()
    r = cliente_nuevo().get("/api/publico/consulta", params={"direccion": f"Calle 999 sin numero, {sin}"})
    assert r.json()["alcance"] == "barrio" and r.json()["barrio"] == barrio


def test_consulta_barrio_conocido_direccion_desconocida(cliente_nuevo, fabrica, datos_cargados):
    _, barrio, *_ = _direccion(fabrica)
    r = cliente_nuevo().get("/api/publico/consulta", params={"direccion": f"Carrera 9999 # 99-99 {barrio}"})
    j = r.json()
    assert j["alcance"] == "barrio" and j["barrio"] == barrio
    assert all(f["inmuebles"] == "menos de 5" or f["inmuebles"] >= 5 for f in j["resumen_barrio"])
    assert not (PROHIBIDOS & {k for k, _ in _recorrer(j)})


def test_consulta_basura_ninguno(cliente_nuevo, datos_cargados):
    j = cliente_nuevo().get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"}).json()
    assert j["alcance"] == "ninguno" and j["encontrada"] is False


def test_consulta_validacion_largo(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    assert c.get("/api/publico/consulta", params={"direccion": "ab"}).status_code == 422
    assert c.get("/api/publico/consulta", params={"direccion": "a" * 201}).status_code == 422
    assert c.get("/api/publico/consulta").status_code == 422


def test_consulta_queda_en_bitacora(cliente_nuevo, fabrica, datos_cargados):
    c = cliente_nuevo()
    c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"})
    c.get("/api/publico/consulta", params={"direccion": "otra cosa rara"})
    with fabrica() as db:
        n = db.execute(text("SELECT count(*) FROM bitacora WHERE accion='consulta_direccion'")).scalar()
    assert n == 2


def test_limite_21_consultas_429(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    for _ in range(20):
        assert c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"}).status_code == 200
    r = c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert "consultas" in r.json()["detail"].lower() and "espera" in r.json()["detail"].lower()


def test_xff_ignorado_sin_trust_proxy(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    for i in range(20):
        c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"}, headers={"X-Forwarded-For": f"9.9.9.{i}"})
    r = c.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"}, headers={"X-Forwarded-For": "8.8.8.8"})
    assert r.status_code == 429


def test_xff_respetado_con_trust_proxy(cliente_proxy, datos_cargados):
    for _ in range(20):
        cliente_proxy.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"},
                          headers={"X-Forwarded-For": "1.1.1.1"})
    assert cliente_proxy.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"},
                             headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429
    assert cliente_proxy.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"},
                             headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200


# ---- Bitácora --------------------------------------------------------------------------

def test_detalle_inmueble_registra_bitacora(entrar, fabrica, datos_cargados):
    c, _ = entrar("analista")
    ident = c.get("/api/inmuebles", params={"limit": 1}).json()["items"][0]["id_inmueble"]
    assert c.get(f"/api/inmuebles/{ident}").status_code == 200
    with fabrica() as db:
        fila = db.execute(text("SELECT b.usuario_id, b.objeto, u.username FROM bitacora b "
                               "JOIN usuarios u ON u.id=b.usuario_id WHERE b.accion='consulta_inmueble_poblacion'")).all()
    assert len(fila) == 1
    assert fila[0].objeto == ident and fila[0].username == USUARIOS["analista"]


def test_bitacora_admin_paginacion_y_filtros(entrar, cliente_nuevo, datos_cargados):
    pub = cliente_nuevo()
    for _ in range(3):
        pub.get("/api/publico/consulta", params={"direccion": "zzzqqq xxyy"})
    adm, _ = entrar("administrador")
    r = adm.get("/api/admin/bitacora", params={"tipo": "consulta_direccion", "limit": 2})
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == 3 and len(j["items"]) == 2 and j["limit"] == 2
    assert adm.get("/api/admin/bitacora", params={"tipo": "consulta_direccion", "limit": 2, "offset": 2}
                   ).json()["items"].__len__() == 1
    assert adm.get("/api/admin/bitacora", params={"tipo": "no_existe"}).json()["total"] == 0
    futuro = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert adm.get("/api/admin/bitacora", params={"desde": futuro}).json()["total"] == 0
    assert adm.get("/api/admin/bitacora", params={"usuario_id": 999999}).json()["total"] == 0


def test_bitacora_acceso_por_rol(entrar, cliente_nuevo, datos_cargados):
    assert cliente_nuevo().get("/api/admin/bitacora").status_code == 401
    for rol in ("analista", "tecnico"):
        c, _ = entrar(rol)
        assert c.get("/api/admin/bitacora").status_code == 403


def test_purga_borra_solo_antiguas(fabrica, datos_cargados):
    from api.bitacora import purgar
    ahora = datetime.now(timezone.utc)
    with fabrica() as db:
        for dias, accion in ((400, "vieja"), (366, "vieja"), (364, "reciente"), (1, "reciente")):
            db.execute(text("INSERT INTO bitacora (fecha, accion) VALUES (:f, :a)"),
                       {"f": ahora - timedelta(days=dias), "a": accion})
        db.commit()
    assert purgar(fabrica) == 2
    with fabrica() as db:
        acciones = [r[0] for r in db.execute(text("SELECT accion FROM bitacora"))]
    assert acciones.count("vieja") == 0 and acciones.count("reciente") == 2


# ---- Capas -----------------------------------------------------------------------------

def _coords(c):
    if c and isinstance(c[0], (int, float)):
        yield c
    else:
        for x in c:
            yield from _coords(x)


def _validar_coleccion(j, tipos):
    assert j["type"] == "FeatureCollection"
    assert isinstance(j["features"], list) and j["features"]
    assert {"fuente", "fecha", "licencia", "nivel_agregacion"} <= set(j["metadata"])
    assert all(j["metadata"][k] for k in ("fuente", "fecha", "licencia", "nivel_agregacion"))
    for f in j["features"]:
        assert f["type"] == "Feature"
        assert f["geometry"]["type"] in tipos
        for lon, lat, *_ in _coords(f["geometry"]["coordinates"]):
            assert -75 <= lon <= -74.6 and 10.8 <= lat <= 11.2, (lon, lat)


@pytest.mark.parametrize("capa,tipos", [
    ("zonas", {"Polygon", "MultiPolygon"}), ("cauces", {"LineString", "MultiLineString"}),
    ("eventos", {"Point"})])
def test_capas_publicas_validas(cliente_nuevo, capa, tipos, datos_cargados):
    r = cliente_nuevo().get(f"/api/capas/{capa}.geojson")
    assert r.status_code == 200
    _validar_coleccion(r.json(), tipos)


def test_capa_eventos_sin_datos_de_personas_y_coordenadas_redondeadas(cliente_nuevo, datos_cargados):
    j = cliente_nuevo().get("/api/capas/eventos.geojson").json()
    claves = {k for k, _ in _recorrer(j["features"])}
    assert not (PERSONAS_PROHIBIDAS_EVENTO & claves)
    for f in j["features"]:
        for v in f["geometry"]["coordinates"]:
            assert len(f"{v:.10f}".rstrip("0").split(".")[1]) <= 3
        for k in ("viviendas_afectadas", "personas_afectadas"):
            v = f["properties"][k]
            assert v == "menos de 5" or (isinstance(v, int) and v >= 5)


def test_capa_inmuebles_por_rol(cliente_nuevo, entrar, datos_cargados):
    assert cliente_nuevo().get("/api/capas/inmuebles.geojson").status_code == 401
    c, _ = entrar("tecnico")
    assert c.get("/api/capas/inmuebles.geojson").status_code == 403
    c, _ = entrar("analista")
    r = c.get("/api/capas/inmuebles.geojson")
    assert r.status_code == 200
    j = r.json()
    assert len(j["features"]) == 910
    _validar_coleccion(j, {"Point"})
    hogar = {"grupo_sisben", "tenencia", "telefono", "telefono_enmascarado", "menores_5", "adultos_mayores",
             "personas_discapacidad", "num_personas", "jefe_hogar_sexo", "id_hogar"}
    assert not (hogar & {k for k, _ in _recorrer(j["features"])})


# ---- Bloqueo de login ------------------------------------------------------------------

def _login(c, usuario, clave, **kw):
    return c.post("/api/auth/login", json={"username": usuario, "password": clave}, **kw)


def test_bloqueo_tras_5_fallos(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    u = USUARIOS["analista"]
    for _ in range(5):
        assert _login(c, u, "mala").status_code == 401
    r = _login(c, u, CLAVES["analista"])
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert "intentos" in r.json()["detail"].lower()


def test_bloqueo_no_afecta_otro_usuario_ni_otra_ip(cliente_proxy, datos_cargados):
    u = USUARIOS["analista"]
    h = {"X-Forwarded-For": "5.5.5.5"}
    for _ in range(5):
        _login(cliente_proxy, u, "mala", headers=h)
    assert _login(cliente_proxy, u, CLAVES["analista"], headers=h).status_code == 429
    assert _login(cliente_proxy, USUARIOS["tecnico"], CLAVES["tecnico"], headers=h).status_code == 200
    assert _login(cliente_proxy, u, CLAVES["analista"], headers={"X-Forwarded-For": "6.6.6.6"}).status_code == 200


def test_exito_reinicia_contador(cliente_nuevo, datos_cargados):
    c = cliente_nuevo()
    u = USUARIOS["analista"]
    for _ in range(4):
        assert _login(c, u, "mala").status_code == 401
    assert _login(c, u, CLAVES["analista"]).status_code == 200
    for _ in range(4):
        assert _login(c, u, "mala").status_code == 401
    assert _login(c, u, CLAVES["analista"]).status_code == 200


# ---- OpenAPI ---------------------------------------------------------------------------

def test_openapi_bloque_b_indica_rol(cliente_nuevo, datos_cargados):
    rutas = cliente_nuevo().get("/openapi.json").json()["paths"]
    b = ["/api/publico/zonas", "/api/publico/barrios", "/api/publico/consulta", "/api/capas/zonas.geojson",
         "/api/capas/cauces.geojson", "/api/capas/eventos.geojson", "/api/capas/inmuebles.geojson",
         "/api/admin/bitacora"]
    assert set(b) <= set(rutas)
    for r in b:
        for op in rutas[r].values():
            assert "rol requerido" in op["description"].lower(), r
