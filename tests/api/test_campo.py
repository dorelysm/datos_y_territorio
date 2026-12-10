"""Pruebas de F8 (API): asignaciones de zonas, lista del técnico e ingesta de visitas de campo."""
from __future__ import annotations

import secrets
import uuid

import pytest
from sqlalchemy import text

from api.config import ConfigError, Settings
from tests.api.conftest import USUARIOS

TOKEN = "t" * 40
CAMPOS_FISICOS = ("material_predominante", "estado_estructural", "tipo_ocupacion", "fecha_ultima_visita",
                  "sin_visita", "construccion_nueva", "dato_imputado")
PROHIBIDAS = ("poblacion", "hogar", "habitante", "persona", "ingreso", "edad", "jefe")


def H(csrf):
    return {"X-CSRF-Token": csrf}


# ---- Fixtures ---------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def limpiar(fabrica, datos_cargados):
    def _borrar():
        with fabrica() as db:
            for t in ("asignaciones", "visitas", "seguimiento", "bitacora"):
                db.execute(text(f"DELETE FROM {t}"))
            db.execute(text("DELETE FROM parametros WHERE clave='resultados_desactualizados'"))
            db.commit()
    _borrar()
    yield
    _borrar()


@pytest.fixture
def guardar(fabrica):
    """guardar(ids): toma una foto de los inmuebles que la prueba va a tocar y la restaura al final."""
    fotos: dict[str, dict] = {}

    def _guardar(*ids):
        with fabrica() as db:
            for i in ids:
                if i not in fotos:
                    fotos[i] = dict(db.execute(text(
                        f"SELECT {', '.join(CAMPOS_FISICOS)} FROM inmuebles WHERE id_inmueble=:i"), {"i": i}).mappings().one())
    yield _guardar
    with fabrica() as db:
        for i, f in fotos.items():
            sets = ", ".join(f"{k}=:{k}" for k in f)
            db.execute(text(f"UPDATE inmuebles SET {sets} WHERE id_inmueble=:i"), {**f, "i": i})
        db.commit()


@pytest.fixture
def con_token(app, settings):
    original = app.state.settings
    app.state.settings = settings.model_copy(update={"CAMPO_INGEST_TOKEN": TOKEN})
    yield TOKEN
    app.state.settings = original


@pytest.fixture
def zonas(fabrica):
    with fabrica() as db:
        filas = db.execute(text("SELECT id_zona FROM inmuebles WHERE id_zona IS NOT NULL GROUP BY id_zona "
                                "ORDER BY count(*) DESC, id_zona LIMIT 2")).scalars().all()
    assert len(filas) == 2
    return filas


@pytest.fixture
def ids_tecnico(fabrica):
    with fabrica() as db:
        return db.execute(text("SELECT id FROM usuarios WHERE username='u_tecnico'")).scalar()


@pytest.fixture
def ids_analista(fabrica):
    with fabrica() as db:
        return db.execute(text("SELECT id FROM usuarios WHERE username='u_analista'")).scalar()


def _asignar(fabrica, usuario_id, id_zona):
    with fabrica() as db:
        db.execute(text("INSERT INTO asignaciones (usuario_id, id_zona, creado_en) VALUES (:u, :z, now())"),
                   {"u": usuario_id, "z": id_zona})
        db.commit()


def _inmuebles_de(fabrica, zona):
    with fabrica() as db:
        return db.execute(text("SELECT id_inmueble FROM inmuebles WHERE id_zona=:z ORDER BY id_inmueble"),
                          {"z": zona}).scalars().all()


def _valores_cerrados(fabrica):
    with fabrica() as db:
        def uno(col, excluir=None):
            sql = f"SELECT DISTINCT {col} FROM inmuebles WHERE {col} IS NOT NULL ORDER BY {col}"
            return db.execute(text(sql)).scalars().all()
        return {c: uno(c) for c in ("material_predominante", "estado_estructural", "tipo_ocupacion")}


def _visita(id_inmueble, valores, version=1, id_visita=None, **extra):
    v = {"id_visita": str(id_visita or uuid.uuid4()), "version": version, "id_inmueble": id_inmueble,
         "tecnico": USUARIOS["tecnico"], "fecha_hora": "2026-12-01T10:00:00+00:00",
         "material_predominante": valores["material_predominante"][0],
         "estado_estructural": valores["estado_estructural"][0],
         "tipo_ocupacion": valores["tipo_ocupacion"][0], "estado_seguimiento": "visitado"}
    v.update(extra)
    return v


def _enviar(cliente, visitas, token=TOKEN):
    headers = {"X-Campo-Token": token} if token is not None else {}
    return cliente.post("/api/campo/visitas", json={"visitas": visitas}, headers=headers)


def _contar(fabrica, tabla, donde="true"):
    with fabrica() as db:
        return db.execute(text(f"SELECT count(*) FROM {tabla} WHERE {donde}")).scalar()


def _claves(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _claves(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from _claves(x)


# ---- Asignaciones -----------------------------------------------------------------------------

def test_admin_crea_lista_y_borra_asignacion(entrar, ids_tecnico, zonas, fabrica):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": zonas[0]}, headers=H(csrf))
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["usuario_id"] == ids_tecnico and a["id_zona"] == zonas[0] and a["username"] == "u_tecnico"
    r = adm.get("/api/admin/asignaciones")
    assert r.status_code == 200 and [x["id"] for x in r.json()] == [a["id"]]
    assert adm.delete(f"/api/admin/asignaciones/{a['id']}", headers=H(csrf)).status_code == 204
    assert adm.get("/api/admin/asignaciones").json() == []
    assert adm.delete(f"/api/admin/asignaciones/{a['id']}", headers=H(csrf)).status_code == 404


def test_asignacion_duplicada_409(entrar, ids_tecnico, zonas):
    adm, csrf = entrar("administrador")
    cuerpo = {"usuario_id": ids_tecnico, "id_zona": zonas[0]}
    assert adm.post("/api/admin/asignaciones", json=cuerpo, headers=H(csrf)).status_code == 201
    assert adm.post("/api/admin/asignaciones", json=cuerpo, headers=H(csrf)).status_code == 409


def test_asignar_a_no_tecnico_422(entrar, ids_analista, zonas):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/asignaciones", json={"usuario_id": ids_analista, "id_zona": zonas[0]}, headers=H(csrf))
    assert r.status_code == 422


def test_asignar_zona_inexistente_422(entrar, ids_tecnico):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": "ZZ-99"}, headers=H(csrf))
    assert r.status_code == 422


def test_asignar_usuario_inexistente_404(entrar, zonas):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/asignaciones", json={"usuario_id": 99999999, "id_zona": zonas[0]}, headers=H(csrf))
    assert r.status_code == 404


@pytest.mark.parametrize("rol", ["analista", "tecnico"])
def test_asignaciones_prohibidas_a_otros_roles(entrar, rol, ids_tecnico, zonas):
    c, csrf = entrar(rol)
    assert c.get("/api/admin/asignaciones").status_code == 403
    r = c.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": zonas[0]}, headers=H(csrf))
    assert r.status_code == 403
    assert c.delete("/api/admin/asignaciones/1", headers=H(csrf)).status_code == 403


def test_asignaciones_sin_sesion_401(cliente_nuevo, ids_tecnico, zonas):
    c = cliente_nuevo()
    assert c.get("/api/admin/asignaciones").status_code == 401
    assert c.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": zonas[0]}).status_code == 401
    assert c.delete("/api/admin/asignaciones/1").status_code == 401


def test_asignaciones_exigen_csrf(entrar, ids_tecnico, zonas, fabrica):
    adm, csrf = entrar("administrador")
    r = adm.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": zonas[0]})
    assert r.status_code in (400, 403) and _contar(fabrica, "asignaciones") == 0
    _asignar(fabrica, ids_tecnico, zonas[0])
    with fabrica() as db:
        ident = db.execute(text("SELECT id FROM asignaciones")).scalar()
    assert adm.delete(f"/api/admin/asignaciones/{ident}").status_code in (400, 403)
    assert _contar(fabrica, "asignaciones") == 1


def test_asignaciones_en_bitacora(entrar, ids_tecnico, zonas):
    adm, csrf = entrar("administrador")
    a = adm.post("/api/admin/asignaciones", json={"usuario_id": ids_tecnico, "id_zona": zonas[0]},
                 headers=H(csrf)).json()
    adm.delete(f"/api/admin/asignaciones/{a['id']}", headers=H(csrf))
    items = adm.get("/api/admin/bitacora").json()["items"]
    por_accion = {e["accion"]: e for e in items}
    assert por_accion["asignacion_crear"]["objeto"] == "u_tecnico"
    assert zonas[0] in por_accion["asignacion_crear"]["detalle"]
    assert "asignacion_quitar" in por_accion and por_accion["asignacion_quitar"]["usuario_id"]


# ---- Lista del técnico --------------------------------------------------------------------------

def test_mi_lista_solo_zona_asignada_con_orden(entrar, fabrica, zonas, ids_tecnico, guardar):
    ids = _inmuebles_de(fabrica, zonas[0])
    assert len(ids) >= 5
    guardar(*ids[:4])
    with fabrica() as db:  # variedad: nueva+sin visita, nueva ya visitada, imputado, y el resto
        db.execute(text("UPDATE inmuebles SET construccion_nueva=true, sin_visita=true, dato_imputado=false "
                        "WHERE id_inmueble=:i"), {"i": ids[3]})
        db.execute(text("UPDATE inmuebles SET construccion_nueva=true, sin_visita=false, dato_imputado=true "
                        "WHERE id_inmueble=:i"), {"i": ids[2]})
        db.execute(text("UPDATE inmuebles SET construccion_nueva=false, sin_visita=false, dato_imputado=true "
                        "WHERE id_inmueble=:i"), {"i": ids[1]})
        db.execute(text("UPDATE inmuebles SET construccion_nueva=false, dato_imputado=false, nivel_amenaza='Alta' "
                        "WHERE id_inmueble=:i"), {"i": ids[0]})
        db.commit()
        filas = db.execute(text("SELECT id_inmueble, construccion_nueva, sin_visita, dato_imputado, nivel_amenaza "
                                "FROM inmuebles WHERE id_zona=:z"), {"z": zonas[0]}).all()
    _asignar(fabrica, ids_tecnico, zonas[0])

    def clave(f):
        i, cn, sv, di, nivel = f
        p = 0 if (cn and sv) else 1 if di else 2 if (nivel or "").lower() == "alta" else 3
        return (p, i)
    esperado = [f[0] for f in sorted(filas, key=clave)]
    assert esperado[0] == ids[3]

    c, _ = entrar("tecnico")
    r = c.get("/api/campo/mi-lista")
    assert r.status_code == 200
    cuerpo = r.json()
    assert [x["id_inmueble"] for x in cuerpo["inmuebles"]] == esperado
    assert {x["id_zona"] for x in cuerpo["inmuebles"]} == {zonas[0]}
    assert not [k for k in _claves(cuerpo) if any(p in k.lower() for p in PROHIBIDAS)]


def test_mi_lista_listas_cerradas(entrar, fabrica, zonas, ids_tecnico):
    _asignar(fabrica, ids_tecnico, zonas[0])
    c, _ = entrar("tecnico")
    listas = c.get("/api/campo/mi-lista").json()["listas"]
    esperado = _valores_cerrados(fabrica)
    for campo, valores in esperado.items():
        assert listas[campo] == sorted(valores) and valores, campo
    assert set(listas["estado_seguimiento"]) == {"identificado", "visitado", "en intervención", "resuelto",
                                                 "pendiente de concepto técnico"}


def test_mi_lista_sin_zonas_vacia(entrar):
    c, _ = entrar("tecnico")
    r = c.get("/api/campo/mi-lista")
    assert r.status_code == 200 and r.json()["inmuebles"] == []


def test_mi_lista_otros_roles_y_anonimo(entrar, cliente_nuevo):
    for rol in ("analista", "administrador"):
        c, _ = entrar(rol)
        assert c.get("/api/campo/mi-lista").status_code == 403
    assert cliente_nuevo().get("/api/campo/mi-lista").status_code == 401


# ---- Ingesta --------------------------------------------------------------------------------------

def test_ingesta_sin_token_configurado_503(cliente_nuevo, fabrica, zonas):
    c = cliente_nuevo()
    r = c.post("/api/campo/visitas", json={"visitas": [{}]}, headers={"X-Campo-Token": TOKEN})
    assert r.status_code == 503


@pytest.mark.parametrize("token", [None, "", "incorrecto", "t" * 39, "t" * 41])
def test_ingesta_token_invalido_401(cliente_nuevo, con_token, token):
    r = _enviar(cliente_nuevo(), [{}], token=token)
    assert r.status_code == 401


def test_ingesta_lote_valido_y_repetido(cliente_nuevo, con_token, fabrica, zonas, guardar):
    ids = _inmuebles_de(fabrica, zonas[0])[:2]
    guardar(*ids)
    valores = _valores_cerrados(fabrica)
    lote = [_visita(i, valores) for i in ids]
    c = cliente_nuevo()
    r = _enviar(c, lote)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert (cuerpo["aceptadas"], cuerpo["duplicadas"], cuerpo["rechazadas"]) == (2, 0, 0)
    assert {x["estado"] for x in cuerpo["resultados"]} == {"aceptada"}
    assert _contar(fabrica, "visitas") == 2 and _contar(fabrica, "seguimiento") == 2
    r = _enviar(c, lote)
    cuerpo = r.json()
    assert (cuerpo["aceptadas"], cuerpo["duplicadas"], cuerpo["rechazadas"]) == (0, 2, 0)
    assert {x["estado"] for x in cuerpo["resultados"]} == {"duplicada"}
    assert _contar(fabrica, "visitas") == 2 and _contar(fabrica, "seguimiento") == 2


def test_version_2_actualiza_inmueble_y_agrega_seguimiento(cliente_nuevo, con_token, fabrica, zonas, guardar):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    guardar(ident)
    valores = _valores_cerrados(fabrica)
    with fabrica() as db:
        db.execute(text("UPDATE inmuebles SET sin_visita=true, fecha_ultima_visita=NULL WHERE id_inmueble=:i"),
                   {"i": ident})
        db.commit()
    nueva = {k: v[-1] for k, v in valores.items()}
    idv = uuid.uuid4()
    c = cliente_nuevo()
    assert _enviar(c, [_visita(ident, valores, 1, idv)]).json()["aceptadas"] == 1
    r = _enviar(c, [_visita(ident, valores, 2, idv, fecha_hora="2026-12-05T08:30:00+00:00", **nueva)])
    assert r.json()["aceptadas"] == 1
    with fabrica() as db:
        fila = db.execute(text("SELECT material_predominante, estado_estructural, tipo_ocupacion, "
                               "fecha_ultima_visita::text AS f, sin_visita FROM inmuebles WHERE id_inmueble=:i"),
                          {"i": ident}).mappings().one()
    assert fila["material_predominante"] == nueva["material_predominante"]
    assert fila["estado_estructural"] == nueva["estado_estructural"]
    assert fila["tipo_ocupacion"] == nueva["tipo_ocupacion"]
    assert fila["f"] == "2026-12-05" and fila["sin_visita"] is False
    assert _contar(fabrica, "visitas", f"id_visita='{idv}'") == 2
    assert _contar(fabrica, "seguimiento", f"id_inmueble='{ident}'") == 2  # una por versión nueva aplicada


def test_version_antigua_se_guarda_sin_cambiar_inmueble(cliente_nuevo, con_token, fabrica, zonas, guardar):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    guardar(ident)
    valores = _valores_cerrados(fabrica)
    if len(valores["material_predominante"]) < 2:
        pytest.skip("Se necesitan al menos dos materiales distintos.")
    idv = uuid.uuid4()
    c = cliente_nuevo()
    v2 = _visita(ident, valores, 2, idv, material_predominante=valores["material_predominante"][1],
                 fecha_hora="2026-12-05T08:00:00+00:00")
    assert _enviar(c, [v2]).json()["aceptadas"] == 1
    seg_antes = _contar(fabrica, "seguimiento")
    v1 = _visita(ident, valores, 1, idv, material_predominante=valores["material_predominante"][0],
                 fecha_hora="2026-12-01T08:00:00+00:00")
    assert _enviar(c, [v1]).json()["aceptadas"] == 1
    assert _contar(fabrica, "visitas", f"id_visita='{idv}'") == 2
    assert _contar(fabrica, "seguimiento") == seg_antes
    with fabrica() as db:
        fila = db.execute(text("SELECT material_predominante, fecha_ultima_visita::text AS f FROM inmuebles "
                               "WHERE id_inmueble=:i"), {"i": ident}).mappings().one()
    assert fila["material_predominante"] == valores["material_predominante"][1] and fila["f"] == "2026-12-05"


def _rechazada(cliente, visita, fabrica):
    r = _enviar(cliente, [visita])
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert (cuerpo["aceptadas"], cuerpo["rechazadas"]) == (0, 1), cuerpo
    assert cuerpo["resultados"][0]["estado"] == "rechazada" and cuerpo["resultados"][0]["motivo"]
    assert _contar(fabrica, "visitas") == 0 and _contar(fabrica, "seguimiento") == 0
    return cuerpo["resultados"][0]["motivo"]


def test_rechazos_por_validacion(cliente_nuevo, con_token, fabrica, zonas):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    valores = _valores_cerrados(fabrica)
    c = cliente_nuevo()
    _rechazada(c, _visita("INM-NO-EXISTE", valores), fabrica)
    _rechazada(c, _visita(ident, valores, material_predominante="adobe-inventado"), fabrica)
    _rechazada(c, _visita(ident, valores, estado_estructural="inventado"), fabrica)
    _rechazada(c, _visita(ident, valores, tipo_ocupacion="inventado"), fabrica)
    _rechazada(c, _visita(ident, valores, tiene_foto=True), fabrica)
    _rechazada(c, _visita(ident, valores, tiene_foto=True, foto_sha256="xyz"), fabrica)
    _rechazada(c, _visita(ident, valores, campo_extra="x"), fabrica)
    _rechazada(c, _visita(ident, valores, fecha_hora="2026-12-01T10:00:00"), fabrica)
    _rechazada(c, _visita(ident, valores, estado_seguimiento="inventado"), fabrica)
    _rechazada(c, _visita(ident, valores, version=0), fabrica)


def test_foto_con_huella_se_acepta(cliente_nuevo, con_token, fabrica, zonas, guardar):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    guardar(ident)
    valores = _valores_cerrados(fabrica)
    r = _enviar(cliente_nuevo(), [_visita(ident, valores, tiene_foto=True, foto_sha256="A" * 64)])
    assert r.json()["aceptadas"] == 1
    with fabrica() as db:
        assert db.execute(text("SELECT foto_sha256 FROM visitas")).scalar() == "a" * 64


def test_lote_mixto_acepta_y_rechaza(cliente_nuevo, con_token, fabrica, zonas, guardar):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    guardar(ident)
    valores = _valores_cerrados(fabrica)
    r = _enviar(cliente_nuevo(), [_visita(ident, valores), _visita("INM-NO-EXISTE", valores)])
    c = r.json()
    assert (c["aceptadas"], c["duplicadas"], c["rechazadas"]) == (1, 0, 1)


def test_lote_de_201_422_y_vacio_422(cliente_nuevo, con_token, fabrica, zonas):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    valores = _valores_cerrados(fabrica)
    c = cliente_nuevo()
    assert _enviar(c, [_visita(ident, valores) for _ in range(201)]).status_code == 422
    assert _enviar(c, []).status_code == 422
    assert _contar(fabrica, "visitas") == 0


def test_lote_de_200_se_procesa(cliente_nuevo, con_token, fabrica, zonas, guardar, monkeypatch):
    monkeypatch.setattr("api.recalculo.recalcular", lambda motivo: False)
    ids = _inmuebles_de(fabrica, zonas[0])
    guardar(*ids)
    valores = _valores_cerrados(fabrica)
    r = _enviar(cliente_nuevo(), [_visita(ids[n % len(ids)], valores) for n in range(200)])
    assert r.status_code == 200 and r.json()["aceptadas"] == 200


def test_ingesta_marca_resultados_desactualizados(cliente_nuevo, entrar, con_token, fabrica, zonas, guardar):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    guardar(ident)
    valores = _valores_cerrados(fabrica)
    with fabrica() as db:
        db.execute(text("DELETE FROM resultados_riesgo"))
        db.execute(text("INSERT INTO resultados_riesgo (id_inmueble, puntaje, posicion) VALUES (:i, 1.0, 1)"),
                   {"i": ident})
        db.commit()
    adm, _ = entrar("administrador")
    try:
        assert adm.get("/api/resultados").status_code == 200
        assert _enviar(cliente_nuevo(), [_visita(ident, valores)]).json()["aceptadas"] == 1
        r = adm.get("/api/resultados")
        assert r.status_code == 409 and "desactualizad" in r.json()["detail"].lower()
    finally:
        with fabrica() as db:
            db.execute(text("DELETE FROM resultados_riesgo"))
            db.commit()


def test_recalculo_una_vez_por_lote_y_bitacora(cliente_nuevo, con_token, fabrica, zonas, guardar, monkeypatch):
    llamadas = []
    monkeypatch.setattr("api.recalculo.recalcular", lambda motivo: llamadas.append(motivo) or False)
    ids = _inmuebles_de(fabrica, zonas[0])[:3]
    guardar(*ids)
    valores = _valores_cerrados(fabrica)
    c = cliente_nuevo()
    assert _enviar(c, [_visita(i, valores) for i in ids]).json()["aceptadas"] == 3
    assert len(llamadas) == 1
    assert _contar(fabrica, "bitacora", "accion='campo_ingesta'") == 1
    with fabrica() as db:
        detalle = db.execute(text("SELECT detalle FROM bitacora WHERE accion='campo_ingesta'")).scalar()
    assert "aceptadas=3" in detalle
    # Un lote sin nada aceptado no recalcula, pero sí queda en bitácora.
    assert _enviar(c, [_visita("INM-NO-EXISTE", valores)]).json()["rechazadas"] == 1
    assert len(llamadas) == 1
    assert _contar(fabrica, "bitacora", "accion='campo_ingesta'") == 2


def test_produccion_rechaza_token_corto():
    base = dict(ENTORNO="prod", SECRET_KEY=secrets.token_urlsafe(48), ADMIN_PASSWORD="una-clave-larga-123",
                DATABASE_URL="postgresql+psycopg://u:clave-segura@db.example.org:5432/x",
                DATA_ENCRYPTION_KEY="cmFuZG9tLWNsYXZlLWZlcm5ldC1wYXJhLXBydWViYXMtMTIzNDU=")
    from cryptography.fernet import Fernet
    base["DATA_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    with pytest.raises(ConfigError, match="CAMPO_INGEST_TOKEN"):
        Settings(**base, CAMPO_INGEST_TOKEN="corto")
    assert Settings(**base, CAMPO_INGEST_TOKEN="t" * 32).CAMPO_INGEST_TOKEN == "t" * 32
    assert Settings(**base).CAMPO_INGEST_TOKEN == ""  # vacío = apagado, válido


# ---- Seguimiento para el técnico ------------------------------------------------------------------

def test_seguimiento_tecnico_en_zona_asignada(entrar, fabrica, zonas, ids_tecnico):
    _asignar(fabrica, ids_tecnico, zonas[0])
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    c, csrf = entrar("tecnico")
    r = c.post(f"/api/inmuebles/{ident}/seguimiento", json={"estado": "visitado", "nota": "ok"}, headers=H(csrf))
    assert r.status_code == 201, r.text
    g = c.get(f"/api/inmuebles/{ident}/seguimiento")
    assert g.status_code == 200 and g.json()["estado_actual"] == "visitado"
    assert not [k for k in _claves(g.json()) if any(p in k.lower() for p in PROHIBIDAS)]
    assert not [k for k in _claves(r.json()) if any(p in k.lower() for p in PROHIBIDAS)]


def test_seguimiento_tecnico_fuera_de_zona_403(entrar, fabrica, zonas, ids_tecnico):
    _asignar(fabrica, ids_tecnico, zonas[0])
    ajeno = _inmuebles_de(fabrica, zonas[1])[0]
    c, csrf = entrar("tecnico")
    assert c.get(f"/api/inmuebles/{ajeno}/seguimiento").status_code == 403
    r = c.post(f"/api/inmuebles/{ajeno}/seguimiento", json={"estado": "visitado"}, headers=H(csrf))
    assert r.status_code == 403
    assert _contar(fabrica, "seguimiento") == 0


def test_seguimiento_tecnico_sin_asignaciones_403(entrar, fabrica, zonas):
    ident = _inmuebles_de(fabrica, zonas[0])[0]
    c, _ = entrar("tecnico")
    assert c.get(f"/api/inmuebles/{ident}/seguimiento").status_code == 403


# ---- OpenAPI ----------------------------------------------------------------------------------------

def test_openapi_documenta_rol_requerido(app):
    rutas = app.openapi()["paths"]
    nuevas = [("/api/admin/asignaciones", "get"), ("/api/admin/asignaciones", "post"),
              ("/api/admin/asignaciones/{id_asignacion}", "delete"),
              ("/api/campo/mi-lista", "get"), ("/api/campo/visitas", "post")]
    for ruta, metodo in nuevas:
        assert "Rol requerido" in rutas[ruta][metodo]["description"], (ruta, metodo)
