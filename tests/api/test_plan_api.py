"""Plan F2 contra la base de pruebas: guardar_plan, GET /api/plan, GET /api/plan/resumen y siembra del seguimiento."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, select, text

from tests.test_plan import plan_sintetico

CLAVE = "Clave-ciudadana-segura-1"
NOTA_PRUEBA = "Estado inicial del plan de prevención."


@pytest.fixture(autouse=True)
def restaurar_estado_del_plan(fabrica):
    """Guarda el plan, su resumen y la marca de plan desactualizado; al terminar los restablece y borra el seguimiento
    y los ciudadanos de prueba que se hayan creado."""
    from api import modelos as m
    from api.carga import CLAVE_PLAN_DESACTUALIZADO
    with fabrica() as db:
        filas = [{c.name: getattr(r, c.name) for c in m.PlanPrevencion.__table__.columns}
                 for r in db.scalars(select(m.PlanPrevencion)).all()]
        params = {k: (db.get(m.Parametro, k).valor if db.get(m.Parametro, k) is not None else None)
                  for k in ("plan_meta", CLAVE_PLAN_DESACTUALIZADO)}
        existian = {k: db.get(m.Parametro, k) is not None for k in params}
        previos = set(db.scalars(select(m.Seguimiento.id)).all())
    yield
    with fabrica() as db:
        db.execute(delete(m.Seguimiento).where(m.Seguimiento.id.notin_(previos) if previos else text("true")))
        db.execute(delete(m.PlanPrevencion))
        db.add_all(m.PlanPrevencion(**f) for f in filas)
        for k, valor in params.items():
            db.execute(delete(m.Parametro).where(m.Parametro.clave == k))
            if existian[k]:
                db.add(m.Parametro(clave=k, valor=valor))
        ids = "SELECT id FROM usuarios WHERE username LIKE 'ciu\\_%'"
        for tabla in ("sesiones", "perfiles_ciudadano"):
            db.execute(text(f"DELETE FROM {tabla} WHERE usuario_id IN ({ids})"))
        db.execute(text("DELETE FROM usuarios WHERE username LIKE 'ciu\\_%'"))
        db.commit()


def _ids_sin_seguimiento(db, n=2):
    from api import modelos as m
    con = select(m.Seguimiento.id_inmueble)
    ids = db.scalars(select(m.Inmueble.id_inmueble).where(m.Inmueble.id_inmueble.notin_(con))
                     .order_by(m.Inmueble.id_inmueble).limit(n)).all()
    assert len(ids) == n, "se necesitan inmuebles sin seguimiento en la base de pruebas"
    return ids


def _guardar(fabrica, estados=None):
    from pipeline import plan as p
    plan = plan_sintetico()
    if estados is not None:
        plan.attrs["seguimiento_inicial"] = estados
    with fabrica() as db:
        p.guardar_plan(db, plan, directorio=None)   # sin escribir archivos en el repositorio
    return plan


def test_guardar_plan_reemplaza_filas_y_quita_la_marca(fabrica, entrar):
    from api import modelos as m
    from api.carga import CLAVE_PLAN_DESACTUALIZADO
    with fabrica() as db:
        db.execute(delete(m.PlanPrevencion))
        db.add(m.PlanPrevencion(orden=99, id_zona="VIEJA", medida="Antigua"))
        db.merge(m.Parametro(clave=CLAVE_PLAN_DESACTUALIZADO, valor={"desde": "x"}))
        db.commit()
    c, _ = entrar("analista")
    assert c.get("/api/plan").status_code == 409            # marcado como desactualizado

    plan = _guardar(fabrica, estados={})
    with fabrica() as db:
        filas = db.scalars(select(m.PlanPrevencion).order_by(m.PlanPrevencion.orden)).all()
        assert [f.orden for f in filas] == [1, 2, 3, 4, 5]              # la fila vieja ya no está
        assert all(f.id_zona != "VIEJA" for f in filas)
        assert db.get(m.Parametro, CLAVE_PLAN_DESACTUALIZADO) is None
        assert db.get(m.Parametro, "plan_meta") is not None
        assert filas[1].costo_estimado == 1_953_000_000

    r = c.get("/api/plan")
    assert r.status_code == 200, r.text
    assert len(r.json()) == len(plan) == 5
    assert r.json()[0]["medida"] == "Reubicar"


def test_resumen_del_plan_para_analista_sin_datos_de_hogar(fabrica, entrar):
    _guardar(fabrica, estados={})
    r = entrar("analista")[0].get("/api/plan/resumen")
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert {"totales", "zonas", "costos", "supuestos"} <= set(cuerpo)
    assert cuerpo["totales"]["criticos_antes"] == 3 and cuerpo["totales"]["criticos_despues"] == 1
    assert [z["id_zona"] for z in cuerpo["zonas"]] == ["ZD", "ZV"]
    texto = r.text.lower()
    for clave in ("id_inmueble", "id_hogar", "hogares", "documento", "nombre", "direccion", "telefono", "menores_5"):
        assert clave not in texto, f"el resumen expone {clave}"
    assert entrar("administrador")[0].get("/api/plan/resumen").status_code == 200


def test_resumen_exige_sesion_y_rol(fabrica, cliente_nuevo, entrar):
    _guardar(fabrica, estados={})
    assert cliente_nuevo().get("/api/plan/resumen").status_code == 401
    assert entrar("tecnico")[0].get("/api/plan/resumen").status_code == 403
    barrio = None
    with fabrica() as db:
        barrio = db.execute(text("SELECT barrio FROM inmuebles WHERE barrio IS NOT NULL ORDER BY barrio LIMIT 1")).scalar()
    nombre = f"ciu_{uuid.uuid4().hex[:10]}"
    c = cliente_nuevo()
    assert c.post("/api/auth/registro", json={"username": nombre, "password": CLAVE, "barrio": barrio,
                                              "acepta_aviso": True, "acepta_notificaciones": True}).status_code == 201
    assert c.post("/api/auth/login", json={"username": nombre, "password": CLAVE}).status_code == 200
    assert c.get("/api/plan/resumen").status_code == 403


def test_siembra_de_seguimiento_no_pisa_estados_existentes(fabrica):
    from api import modelos as m
    with fabrica() as db:
        con_estado, sin_estado = _ids_sin_seguimiento(db)
        db.add(m.Seguimiento(id_inmueble=con_estado, estado="en obra", nota="dato de campo"))
        db.commit()

    _guardar(fabrica, estados={con_estado: "pendiente de concepto técnico", sin_estado: "identificado"})
    with fabrica() as db:
        a = db.scalars(select(m.Seguimiento).where(m.Seguimiento.id_inmueble == con_estado)).all()
        b = db.scalars(select(m.Seguimiento).where(m.Seguimiento.id_inmueble == sin_estado)).all()
    assert [(x.estado, x.nota) for x in a] == [("en obra", "dato de campo")]   # intacto, sin fila nueva
    assert [(x.estado, x.nota) for x in b] == [("identificado", NOTA_PRUEBA)]

    _guardar(fabrica, estados={sin_estado: "pendiente de concepto técnico"})      # segunda corrida: no duplica
    with fabrica() as db:
        b = db.scalars(select(m.Seguimiento).where(m.Seguimiento.id_inmueble == sin_estado)).all()
    assert [x.estado for x in b] == ["identificado"]
