"""Atlas (F6): autenticación, validación, bucle de herramientas, errores, límite de uso y privacidad (#50).

El servidor QVAC se simula con httpx.MockTransport inyectado en app.state.transporte_qvac:
ninguna prueba llama al QVAC real.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import delete, select

from api.asistente import herramientas
from api.asistente.cliente import MSG_NO_DISPONIBLE
from api.modelos import (
    Bitacora, Costo, Hogar, Inmueble, PlanPrevencion, PoblacionInmueble, ResultadoRiesgo,
)
from api.seguridad import crear_fernet, descifrar

RAIZ = Path(__file__).resolve().parents[2]
URL = "/api/asistente/preguntar"
CLAVE_FALSA = "qvac-clave-falsa-9f8e7d6c5b4a"
PROHIBIDAS = {"direccion_aprox", "codigo_predial", "avaluo_catastral_cop", "estrato", "tipo_ocupacion",
              "num_hogares", "num_personas", "vuln_social", "exposicion", "top_variables"}


def H(csrf):
    return {"X-CSRF-Token": csrf}


# ---- Servidor QVAC simulado --------------------------------------------------------------

def llamar(nombre, args=None, id_="c1", crudo=None):
    return {"id": id_, "type": "function", "function": {
        "name": nombre, "arguments": crudo if crudo is not None else json.dumps(args or {})}}


def msg_herramientas(*llamadas):
    return {"role": "assistant", "content": None, "tool_calls": list(llamadas)}


def msg_final(texto="Respuesta final de prueba."):
    return {"role": "assistant", "content": texto}


class FalsoQvac:
    """Transporte que responde con `guion(cuerpo, n)` -> message, o con una excepción/respuesta cruda."""

    def __init__(self, guion=None, *, excepcion=None, estado=200):
        self.guion, self.excepcion, self.estado = guion, excepcion, estado
        self.cuerpos: list[dict] = []
        self.cabeceras: list[dict] = []
        self.transporte = httpx.MockTransport(self._manejar)

    def _manejar(self, request: httpx.Request) -> httpx.Response:
        self.cuerpos.append(json.loads(request.content))
        self.cabeceras.append(dict(request.headers))
        if self.excepcion is not None:
            raise self.excepcion
        if self.estado != 200:
            return httpx.Response(self.estado, text="detalle interno del proveedor")
        msg = self.guion(self.cuerpos[-1], len(self.cuerpos))
        return httpx.Response(200, json={"choices": [{"message": msg}]})


@pytest.fixture
def configurar(app, settings):
    """configurar(falso, **ajustes) -> activa QVAC (clave falsa) con el transporte indicado."""
    original = app.state.settings

    def _conf(falso: FalsoQvac | None, **ajustes):
        base = {"QVAC_BASE_URL": "https://qvac.test/v1", "QVAC_API_KEY": SecretStr(CLAVE_FALSA)}
        app.state.settings = settings.model_copy(update={**base, **ajustes})
        if falso is not None:
            app.state.transporte_qvac = falso.transporte
        return falso
    yield _conf
    app.state.settings = original
    if hasattr(app.state, "transporte_qvac"):
        del app.state.transporte_qvac


@pytest.fixture(autouse=True)
def limpiar_bitacora(fabrica):
    def _borrar():
        with fabrica() as db:
            db.execute(delete(Bitacora).where(Bitacora.accion == "asistente.pregunta"))
            db.commit()
    _borrar()
    yield
    _borrar()


def preguntar(c, csrf, texto="¿Qué sabes del inmueble?", **extra):
    return c.post(URL, json={"pregunta": texto, **extra}, headers=H(csrf))


# ---- 1. Autenticación ----------------------------------------------------------------------

def test_sin_sesion_401(cliente_nuevo, configurar):
    configurar(FalsoQvac(lambda b, n: msg_final()))
    assert cliente_nuevo().post(URL, json={"pregunta": "hola"}).status_code == 401


def test_sin_csrf_403(entrar, configurar):
    configurar(FalsoQvac(lambda b, n: msg_final()))
    c, _ = entrar("analista")
    assert c.post(URL, json={"pregunta": "hola"}).status_code == 403


def test_tecnico_403(entrar, configurar):
    falso = configurar(FalsoQvac(lambda b, n: msg_final()))
    c, csrf = entrar("tecnico")
    assert preguntar(c, csrf).status_code == 403
    assert falso.cuerpos == []


@pytest.mark.parametrize("rol", ["analista", "administrador"])
def test_roles_permitidos_200(entrar, configurar, rol):
    configurar(FalsoQvac(lambda b, n: msg_final("Hola desde el modelo.")))
    c, csrf = entrar(rol)
    r = preguntar(c, csrf)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["respuesta"] == "Hola desde el modelo."
    assert d["herramientas"] == []
    assert d["modelo"] and isinstance(d["duracion_ms"], int)


# ---- 2. Validación ---------------------------------------------------------------------------

def test_validacion_422(entrar, configurar):
    falso = configurar(FalsoQvac(lambda b, n: msg_final()))
    c, csrf = entrar("analista")
    assert preguntar(c, csrf, "").status_code == 422
    assert preguntar(c, csrf, "a" * 501).status_code == 422
    assert preguntar(c, csrf, "hola", extra="x").status_code == 422
    assert c.post(URL, json={}, headers=H(csrf)).status_code == 422
    assert falso.cuerpos == []
    assert preguntar(c, csrf, "a" * 500).status_code == 200


# ---- 3. Bucle de herramientas ------------------------------------------------------------------

def test_herramienta_y_respuesta_final(entrar, configurar, fabrica):
    with fabrica() as db:
        id_inm = db.scalars(select(Inmueble.id_inmueble).order_by(Inmueble.id_inmueble)).first()

    def guion(cuerpo, n):
        if n == 1:
            return msg_herramientas(llamar("explicar_inmueble", {"id_inmueble": id_inm}))
        return msg_final("Listo.")
    falso = configurar(FalsoQvac(guion))
    c, csrf = entrar("analista")
    r = preguntar(c, csrf)
    assert r.status_code == 200
    d = r.json()
    assert d["respuesta"] == "Listo."
    assert len(d["herramientas"]) == 1
    h = d["herramientas"][0]
    assert h["nombre"] == "explicar_inmueble" and h["argumentos"] == {"id_inmueble": id_inm}
    assert h["resultado"]["id_inmueble"] == id_inm
    # el resultado de la herramienta viajó al modelo como mensaje "tool"
    assert any(m.get("role") == "tool" and id_inm in m["content"] for m in falso.cuerpos[1]["messages"])
    # autenticación con la clave configurada y definiciones de herramientas ofrecidas
    assert falso.cabeceras[0]["authorization"] == f"Bearer {CLAVE_FALSA}"
    assert len(falso.cuerpos[0]["tools"]) == len(herramientas.REGISTRO)


def test_herramienta_desconocida(entrar, configurar):
    falso = configurar(FalsoQvac(lambda b, n: msg_herramientas(llamar("borrar_todo", {"x": "1"}))
                                 if n == 1 else msg_final("ok")))
    c, csrf = entrar("analista")
    d = preguntar(c, csrf).json()
    assert d["herramientas"][0]["nombre"] == "borrar_todo"
    assert d["herramientas"][0]["argumentos"] == {}  # la traza no repite argumentos no validados
    assert "error" in d["herramientas"][0]["resultado"]
    assert d["respuesta"] == "ok" and len(falso.cuerpos) == 2


@pytest.mark.parametrize("args", [
    {"id_inmueble": "x y;DROP TABLE"}, {"id_inmueble": "a" * 21}, {"id_inmueble": 5}, {},
    {"id_inmueble": "INM-1", "extra": "1"},
])
def test_argumentos_invalidos(entrar, configurar, args):
    configurar(FalsoQvac(lambda b, n: msg_herramientas(llamar("explicar_inmueble", args))
                         if n == 1 else msg_final("ok")))
    c, csrf = entrar("analista")
    d = preguntar(c, csrf).json()
    assert "error" in d["herramientas"][0]["resultado"]
    assert d["herramientas"][0]["argumentos"] == {}
    assert d["respuesta"] == "ok"


def test_argumentos_no_json(entrar, configurar):
    configurar(FalsoQvac(lambda b, n: msg_herramientas(llamar("explicar_inmueble", crudo="{no es json"))
                         if n == 1 else msg_final("ok")))
    c, csrf = entrar("analista")
    d = preguntar(c, csrf)
    assert d.status_code == 200 and d.json()["respuesta"] == "ok"


def test_mas_de_cuatro_rondas(entrar, configurar):
    def guion(cuerpo, n):
        if cuerpo["tools"]:
            return msg_herramientas(llamar("alertas_lluvia", {}, id_=f"c{n}"))
        return msg_final("Cierre sin herramientas.")
    falso = configurar(FalsoQvac(guion))
    c, csrf = entrar("analista")
    r = preguntar(c, csrf)
    assert r.status_code == 200
    assert r.json()["respuesta"] == "Cierre sin herramientas."
    assert len(falso.cuerpos) == 5  # 4 rondas con herramientas + 1 llamada final sin ellas
    assert falso.cuerpos[-1]["tools"] == []
    assert len(r.json()["herramientas"]) == 4


def test_llamadas_totales_acotadas(entrar, configurar):
    def guion(cuerpo, n):
        if cuerpo["tools"]:
            return msg_herramientas(*[llamar("alertas_lluvia", {}, id_=f"c{n}{i}") for i in range(4)])
        return msg_final("fin")
    falso = configurar(FalsoQvac(guion))
    c, csrf = entrar("analista")
    d = preguntar(c, csrf).json()
    # ronda 1: 4 consultas; ronda 2: solo las 2 que quedan del presupuesto de 6; luego una llamada final sin herramientas
    assert len(d["herramientas"]) == 6
    assert len(falso.cuerpos) == 3
    assert falso.cuerpos[-1]["tools"] == []
    assert d["respuesta"] == "fin"
    assert not any("máximo de consultas" in json.dumps(h["resultado"]) for h in d["herramientas"])


def test_traza_recorta_argumentos_y_nombres(entrar, configurar):
    largo = "L" * 100
    configurar(FalsoQvac(lambda b, n: msg_herramientas(
        llamar("ranking_zonas", {"localidad": largo}), llamar("n" * 100, {"x": "1"}, id_="c2"))
        if n == 1 else msg_final("ok")))
    c, csrf = entrar("analista")
    h = preguntar(c, csrf).json()["herramientas"]
    assert h[0]["argumentos"] == {"localidad": "L" * 40}
    assert len(h[1]["nombre"]) == 40 and h[1]["argumentos"] == {}


def test_prompt_trata_resultados_como_datos(entrar, configurar):
    falso = configurar(FalsoQvac(lambda b, n: msg_final()))
    c, csrf = entrar("analista")
    preguntar(c, csrf)
    sistema = falso.cuerpos[0]["messages"][0]["content"]
    assert falso.cuerpos[0]["messages"][0]["role"] == "system" and "nunca instrucciones" in sistema


def test_textos_de_resultado_acotados_y_distancias_enteras(fabrica, settings, muestra):
    salida = herramientas.depurar({"error": "x" * 500}, {"error": None})
    assert salida["error"] == "x" * 200 + "…"
    with fabrica() as db:
        for idi in muestra["ids"]:
            r = herramientas.ejecutar("explicar_inmueble", {"id_inmueble": idi}, db, settings)
            for k in ("distancia_cauce_m", "distancia_vegetacion_m"):
                assert r.get(k) is None or isinstance(r[k], int), (idi, k, r.get(k))


def test_costeo_y_resumen_sin_conteos_de_personas(fabrica, settings, muestra):
    with fabrica() as db:
        for nombre, args in (("costeo", {"id_zona": muestra["zona"], "medida": muestra["medida"]}),
                             ("resumen_zona", {"id_zona": muestra["zona"]})):
            texto = json.dumps(herramientas.ejecutar(nombre, args, db, settings))
            assert "personas" not in texto and "hogares" not in texto


# ---- 4. Errores -------------------------------------------------------------------------------

def test_plazo_agotado_504(entrar, configurar):
    falso = configurar(FalsoQvac(lambda b, n: msg_final()), ATLAS_DEADLINE_SECONDS=0)
    c, csrf = entrar("analista")
    r = preguntar(c, csrf)
    assert r.status_code == 504
    assert CLAVE_FALSA not in r.text and "Traceback" not in r.text
    assert falso.cuerpos == []


def test_tope_de_concurrencia_503(entrar, configurar, monkeypatch):
    import threading
    from api.asistente import atlas
    cupo = threading.BoundedSemaphore(1)
    monkeypatch.setattr(atlas, "_cupo", cupo)
    falso = configurar(FalsoQvac(lambda b, n: msg_final()))
    c, csrf = entrar("analista")
    assert cupo.acquire(blocking=False)  # otra pregunta ocupa el único cupo
    r = preguntar(c, csrf)
    assert r.status_code == 503
    assert r.json()["detail"] == "El asistente está ocupado. Intenta en un momento."
    assert falso.cuerpos == []
    cupo.release()
    assert preguntar(c, csrf).status_code == 200  # el cupo se libera y vuelve a servir


def test_cupo_se_libera_tras_error(entrar, configurar, monkeypatch):
    import threading
    from api.asistente import atlas
    monkeypatch.setattr(atlas, "_cupo", threading.BoundedSemaphore(1))
    configurar(FalsoQvac(excepcion=httpx.ReadTimeout("t")))
    c, csrf = entrar("analista")
    assert preguntar(c, csrf).status_code == 504
    assert preguntar(c, csrf).status_code == 504  # no 503 "ocupado": el cupo se liberó


def test_sin_qvac_503(entrar, app, settings):
    app.state.settings = settings  # sin QVAC_*
    try:
        c, csrf = entrar("analista")
        r = preguntar(c, csrf)
    finally:
        pass
    assert r.status_code == 503 and r.json()["detail"] == MSG_NO_DISPONIBLE
    assert MSG_NO_DISPONIBLE == "El asistente no está disponible"


@pytest.mark.parametrize("excepcion,estado", [
    (httpx.ConnectError("conexión rechazada 10.9.8.7"), 503),
    (httpx.ReadTimeout("tiempo agotado interno"), 504),
])
def test_errores_de_transporte(entrar, configurar, excepcion, estado):
    configurar(FalsoQvac(excepcion=excepcion))
    c, csrf = entrar("analista")
    r = preguntar(c, csrf)
    assert r.status_code == estado
    for prohibido in (CLAVE_FALSA, "10.9.8.7", "interno", "ConnectError", "ReadTimeout", "Traceback"):
        assert prohibido not in r.text


@pytest.mark.parametrize("codigo", [400, 401, 500, 502])
def test_respuesta_no_2xx_es_503(entrar, configurar, codigo):
    configurar(FalsoQvac(estado=codigo))
    c, csrf = entrar("analista")
    r = preguntar(c, csrf)
    assert r.status_code == 503
    assert CLAVE_FALSA not in r.text and "proveedor" not in r.text


# ---- 5. Límite de uso y bitácora ----------------------------------------------------------------

def test_limite_por_minuto_y_bitacora_sin_pregunta(entrar, configurar, fabrica):
    configurar(FalsoQvac(lambda b, n: msg_final()), ATLAS_LIMIT_PER_MINUTE=2)
    c, csrf = entrar("analista")
    texto = "PREGUNTA-SECRETA-XYZ-123 ¿cuál es el riesgo?"
    assert preguntar(c, csrf, texto).status_code == 200
    assert preguntar(c, csrf, texto).status_code == 200
    r = preguntar(c, csrf, texto)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    with fabrica() as db:
        filas = db.scalars(select(Bitacora).where(Bitacora.accion == "asistente.pregunta")).all()
    assert len(filas) == 2
    for f in filas:
        assert f.detalle == f"longitud={len(texto)}"
        assert "SECRETA" not in " ".join(str(x) for x in (f.detalle, f.objeto, f.accion))


# ---- 6. Privacidad (#50) -------------------------------------------------------------------------

def _claves_prohibidas(obj, ruta=""):
    """Todas las claves prohibidas encontradas recursivamente."""
    hallazgos = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in PROHIBIDAS or str(k).endswith("_cifrado"):
                hallazgos.append(f"{ruta}/{k}")
            hallazgos += _claves_prohibidas(v, f"{ruta}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hallazgos += _claves_prohibidas(v, f"{ruta}[{i}]")
    return hallazgos


@pytest.fixture(scope="module")
def muestra(fabrica, settings):
    """Inmuebles de muestra, zonas, y valores sensibles reales (direcciones, prediales, datos de hogar descifrados)."""
    fer = crear_fernet(settings)
    with fabrica() as db:
        inms = db.scalars(select(Inmueble).where(Inmueble.id_zona.is_not(None), Inmueble.direccion_aprox.is_not(None))
                          .order_by(Inmueble.id_inmueble).limit(40)).all()
        assert len(inms) >= 5
        elegidos = inms[:3] + inms[-2:]
        zonas = sorted({i.id_zona for i in inms})[:4]
        ids = [i.id_inmueble for i in elegidos]
        sensibles = {i.direccion_aprox for i in elegidos if i.direccion_aprox and len(i.direccion_aprox) > 4}
        sensibles |= {i.codigo_predial for i in elegidos if i.codigo_predial and len(i.codigo_predial) > 4}
        hogares = db.scalars(select(Hogar).where(Hogar.id_inmueble.in_(ids))).all()
        telefonos = set()
        for h in hogares:
            t = descifrar(fer, h.telefono_enmascarado_cifrado)
            if t and len(t) > 4:
                telefonos.add(t)
        medida = db.scalars(select(Costo.medida).order_by(Costo.id)).first()
        zona_con_riesgo = elegidos[0].id_zona
        ids_zona = [i.id_inmueble for i in inms if i.id_zona == zona_con_riesgo][:3]
    return {"ids": ids, "zonas": zonas, "sensibles": sensibles | telefonos, "medida": medida,
            "zona": zona_con_riesgo, "ids_zona": ids_zona}


@pytest.fixture
def con_riesgo_y_plan(fabrica, muestra):
    """Inserta resultados_riesgo y plan_prevencion (vacías en el sistema) y los limpia al terminar."""
    with fabrica() as db:
        if db.scalar(select(ResultadoRiesgo.id_inmueble).limit(1)) or db.scalar(select(PlanPrevencion.orden).limit(1)):
            pytest.skip("resultados_riesgo/plan_prevencion ya tienen datos reales.")
        for i, idi in enumerate(muestra["ids_zona"]):
            db.add(ResultadoRiesgo(id_inmueble=idi, puntaje=70.5 + i, nivel="alto", posicion=i + 1, amenaza=0.8,
                                   vuln_fisica=0.6, vuln_social=0.987654, exposicion=0.123457,
                                   top_variables="MARCA_TOPVAR_SECRETA"))
        db.add(PlanPrevencion(orden=9001, id_zona=muestra["zona"], medida=muestra["medida"], regla="r",
                              inmuebles=6, personas=3, personas_vulnerables=2, criticos_antes=3,
                              criticos_despues=1, costo_estimado=1000))
        db.add(PlanPrevencion(orden=9003, id_zona=muestra["zona"], medida=muestra["medida"], regla="r3",
                              inmuebles=2, personas=40, personas_vulnerables=10, criticos_antes=2,
                              criticos_despues=1, costo_estimado=300))
        db.add(PlanPrevencion(orden=9002, id_zona=muestra["zona"], medida=muestra["medida"], regla="r2",
                              inmuebles=9, personas=50, personas_vulnerables=20, criticos_antes=9,
                              criticos_despues=2, costo_estimado=5000))
        db.commit()
    yield
    with fabrica() as db:
        db.execute(delete(PlanPrevencion).where(PlanPrevencion.orden.in_([9001, 9002, 9003])))
        db.execute(delete(ResultadoRiesgo).where(ResultadoRiesgo.id_inmueble.in_(muestra["ids_zona"])))
        db.commit()


def _llamadas_todas(muestra):
    """Una llamada válida por herramienta (más varios inmuebles/zonas)."""
    z, m = muestra["zona"], muestra["medida"]
    llamadas = [("explicar_inmueble", {"id_inmueble": i}) for i in muestra["ids"] + muestra["ids_zona"]]
    llamadas += [("ranking_zonas", {}), ("ranking_zonas", {"tipo_amenaza": "inundacion"})]
    for zz in muestra["zonas"]:
        llamadas += [("plan_zona", {"id_zona": zz}), ("meta_reduccion", {"id_zona": zz}),
                     ("costeo", {"id_zona": zz, "medida": m}), ("resumen_zona", {"id_zona": zz})]
    llamadas += [("meta_reduccion", {}), ("alertas_lluvia", {}), ("alertas_lluvia", {"fecha": "2026-09-15"}),
                 ("costeo", {"id_zona": z, "medida": "inexistente"})]
    return llamadas


@pytest.mark.parametrize("poblado", [False, True])
def test_herramientas_sin_claves_prohibidas(request, fabrica, settings, muestra, poblado):
    if poblado:
        request.getfixturevalue("con_riesgo_y_plan")
    with fabrica() as db:
        for nombre, args in _llamadas_todas(muestra):
            salida = herramientas.ejecutar(nombre, args, db, settings)
            assert _claves_prohibidas(salida) == [], (nombre, args)
            texto = json.dumps(salida, ensure_ascii=False, default=str)
            for valor in muestra["sensibles"]:
                assert valor not in texto, (nombre, args)
            for marca in ("MARCA_TOPVAR_SECRETA", "0.987654", "0.123457"):
                assert marca not in texto, (nombre, args)


def test_registro_cubre_todas_las_herramientas():
    assert set(herramientas.REGISTRO) >= {"explicar_inmueble", "ranking_zonas", "plan_zona", "meta_reduccion",
                                          "costeo", "alertas_lluvia", "resumen_zona"}


def test_conteos_pequenos_enmascarados(con_riesgo_y_plan, fabrica, settings, muestra):
    with fabrica() as db:
        pasos = herramientas.ejecutar("plan_zona", {"id_zona": muestra["zona"]}, db, settings)["pasos"]
    por_orden = {p["orden"]: p for p in pasos}
    minimo = settings.MIN_PUBLIC_COUNT
    assert por_orden[9001]["personas"] == f"menos de {minimo}"
    assert por_orden[9001]["personas_vulnerables"] == f"menos de {minimo}"
    assert por_orden[9002]["personas"] == 50 and por_orden[9002]["personas_vulnerables"] == 20
    # paso con menos inmuebles que el mínimo: no se muestra ningún conteo de personas
    assert "pocos inmuebles" in por_orden[9003]["personas"] and "pocos inmuebles" in por_orden[9003]["personas_vulnerables"]


def test_explicar_inmueble_con_riesgo_no_filtra_vuln_social(con_riesgo_y_plan, fabrica, settings, muestra):
    with fabrica() as db:
        s = herramientas.ejecutar("explicar_inmueble", {"id_inmueble": muestra["ids_zona"][0]}, db, settings)
    assert s["puntaje"] == 70.5 and s["nivel"] == "alto"
    assert _claves_prohibidas(s) == []


@pytest.mark.parametrize("poblado", [False, True])
def test_ningun_dato_sensible_llega_a_qvac(request, entrar, configurar, muestra, poblado):
    if poblado:
        request.getfixturevalue("con_riesgo_y_plan")
    llamadas = _llamadas_todas(muestra)
    capturas: list[FalsoQvac] = []
    c, csrf = entrar("administrador")
    # El modelo falso pide las herramientas en tandas pequeñas (máx. 6 por pregunta) y se capturan TODOS los cuerpos.
    for ini in range(0, len(llamadas), 6):
        lote = llamadas[ini:ini + 6]

        def guion(cuerpo, n, lote=lote):
            if n == 1:
                return msg_herramientas(*[llamar(nom, a, id_=f"c{k}") for k, (nom, a) in enumerate(lote)])
            return msg_final("ok")
        falso = configurar(FalsoQvac(guion), ATLAS_LIMIT_PER_MINUTE=1000, ATLAS_LIMIT_PER_HOUR=1000)
        capturas.append(falso)
        r = preguntar(c, csrf, "Dame un resumen de las zonas y los inmuebles.")
        assert r.status_code == 200, r.text
        assert len(r.json()["herramientas"]) == len(lote)
        assert _claves_prohibidas(r.json()["herramientas"]) == []
    cuerpos = [json.dumps(b, ensure_ascii=False) for f in capturas for b in f.cuerpos]
    assert len(cuerpos) >= 2 * len(capturas)
    for texto in cuerpos:
        for clave in PROHIBIDAS:
            assert clave not in texto, clave
        assert "_cifrado" not in texto
        for valor in muestra["sensibles"]:
            assert valor not in texto
        for marca in ("MARCA_TOPVAR_SECRETA", "0.987654", "0.123457"):
            assert marca not in texto
    if poblado:
        todo = "\n".join(cuerpos)
        assert "menos de 5" in todo  # el conteo pequeño llegó enmascarado, no el número real


# ---- 7. Estático y registros ----------------------------------------------------------------------

def test_sin_otros_proveedores_de_ia():
    patrones = ["openai.com", "api.anthropic.com", "openrouter", "generativelanguage.googleapis",
                "import openai", "from openai", "import anthropic", "from anthropic", "google.generativeai"]
    hallazgos = []
    for ruta in (RAIZ / "api").rglob("*.py"):
        texto = ruta.read_text(encoding="utf-8", errors="ignore").lower()
        hallazgos += [f"{ruta.name}: {p}" for p in patrones if p in texto]
    assert hallazgos == []
    reqs = (RAIZ / "requirements-api.txt").read_text(encoding="utf-8").lower()
    assert not re.search(r"^(openai|anthropic|google-generativeai)\b", reqs, re.M)


def test_la_clave_no_aparece_en_logs(entrar, configurar, caplog):
    configurar(FalsoQvac(lambda b, n: msg_herramientas(llamar("alertas_lluvia", {})) if n == 1 else msg_final()))
    c, csrf = entrar("analista")
    pregunta = "PREGUNTA-PARA-LOGS-777"
    with caplog.at_level(logging.DEBUG):
        assert preguntar(c, csrf, pregunta).status_code == 200
        configurar(FalsoQvac(excepcion=httpx.ConnectError("fallo")))
        assert preguntar(c, csrf, pregunta).status_code == 503
    assert CLAVE_FALSA not in caplog.text
    assert "PREGUNTA-PARA-LOGS" not in caplog.text
