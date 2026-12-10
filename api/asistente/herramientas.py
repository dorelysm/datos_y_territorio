"""Herramientas que Atlas puede llamar. Cada una lee la base y devuelve un diccionario que pasa por una
lista blanca de claves (recursiva) antes de llegar al modelo o al usuario: lo que no está listado no sale.

Nunca salen: dirección, código predial, avalúo, estrato, ocupación, hogares ni personas por inmueble,
columnas *_cifrado, vulnerabilidad social, exposición ni top_variables."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.carga import CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO
from api.config import Settings
from api.modelos import (
    Costo, EstacionZona, Evento, Inmueble, LluviaHoraria, Parametro, PlanPrevencion, PoblacionInmueble,
    ResultadoRiesgo, Zona,
)
from api.privacidad import ocultar

NO_DISPONIBLE = {"disponible": False, "motivo": "El modelo de riesgo (F1) o el plan (F2) aún no se han calculado."}
MAX_TEXTO = 200
POCOS = "no se muestra (pocos inmuebles)"
_ID = r"^[A-Za-z0-9_\-]{1,20}$"
CLAVES_PROHIBIDAS = {
    "direccion_aprox", "codigo_predial", "avaluo_catastral_cop", "estrato", "tipo_ocupacion", "num_hogares",
    "num_personas", "vuln_social", "exposicion", "top_variables", "id_hogar", "telefono_enmascarado",
}


# ---- Lista blanca ----------------------------------------------------------------------

def depurar(valor: Any, spec: dict | None) -> Any:
    """Conserva solo las claves de `spec` ({clave: None | subspec}); listas usan la misma spec por elemento."""
    if isinstance(valor, list):
        return [depurar(v, spec) for v in valor]
    if isinstance(valor, dict):
        if spec is None:  # diccionario de conteos (claves libres, valores escalares)
            return {str(k): depurar(v, None) for k, v in valor.items()
                    if str(k) not in CLAVES_PROHIBIDAS and not str(k).endswith("_cifrado")}
        salida = {}
        for k, sub in spec.items():
            if k in valor and k not in CLAVES_PROHIBIDAS and not k.endswith("_cifrado"):
                salida[k] = depurar(valor[k], sub)
        return salida
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, str):  # los textos son datos: se acotan (también frenan inyecciones largas)
        return valor if len(valor) <= MAX_TEXTO else valor[:MAX_TEXTO] + "…"
    return valor if isinstance(valor, (int, float, bool)) or valor is None else str(valor)[:MAX_TEXTO]


_BASE = {"error": None, "disponible": None, "motivo": None, "medidas_validas": None}

SPEC_INMUEBLE = {**_BASE, **{k: None for k in (
    "id_inmueble", "barrio", "localidad", "id_zona", "tipo_amenaza", "nivel_amenaza", "distancia_cauce_m",
    "distancia_vegetacion_m", "pendiente_terreno_pct", "uso", "material_predominante", "num_pisos",
    "anio_construccion_aprox", "estado_estructural", "tiene_alcantarillado", "tiene_muro_contencion",
    "eventos_previos", "fecha_ultimo_evento", "dato_imputado", "puntaje", "nivel", "amenaza", "vuln_fisica")}}

_NIVELES = {"por_nivel": None}
SPEC_RANKING = {**_BASE, "filtros": {"tipo_amenaza": None, "localidad": None}, "zonas": {
    "id_zona": None, "nombre_zona": None, "tipo_amenaza": None, "localidad": None, "inmuebles": None,
    "puntaje_promedio": None, "puntaje_maximo": None, "por_nivel": None, "personas": None}}

SPEC_PLAN = {**_BASE, "id_zona": None, "pasos": {k: None for k in (
    "orden", "id_zona", "medida", "regla", "inmuebles", "personas", "personas_vulnerables", "criticos_antes",
    "criticos_despues", "costo_estimado")}}

SPEC_META = {**_BASE, "id_zona": None, "criticos_antes": None, "criticos_despues": None, "reduccion_pct": None,
             "por_zona": {"id_zona": None, "criticos_antes": None, "criticos_despues": None, "reduccion_pct": None}}

SPEC_COSTEO = {**_BASE, "id_zona": None, "medida": None, "unidad": None, "costo_unitario_cop": None,
               "inmuebles": None, "costo_total_cop": None, "fuente": None, "nota": None}

SPEC_ALERTAS = {**_BASE, "fecha": None, "zonas_en_alerta": {
    "id_zona": None, "nombre_zona": None, "umbral_mm_h": None, "max_mm_h": None, "horas_sobre_umbral": None},
    "zonas_evaluadas": None}

SPEC_RESUMEN = {**_BASE, "id_zona": None, "nombre_zona": None, "tipo_amenaza": None, "nivel_amenaza": None,
                "umbral_lluvia_mm_h": None, "inmuebles": None, "por_estado_estructural": None, "por_uso": None,
                "eventos_por_familia": None, "eventos_por_anio": None}


# ---- Utilidades ------------------------------------------------------------------------

def _no_vigente(db: Session) -> dict | None:
    """Mismo criterio que el 409 de api/rutas/plan.py: marcado de desactualizado, o tablas vacías."""
    if db.get(Parametro, CLAVE_DESACTUALIZADO) is not None:
        return NO_DISPONIBLE
    if not db.scalar(select(func.count()).select_from(ResultadoRiesgo)):
        return NO_DISPONIBLE
    return None


def _plan_no_vigente(db: Session) -> dict | None:
    if db.get(Parametro, CLAVE_DESACTUALIZADO) is not None or db.get(Parametro, CLAVE_PLAN_DESACTUALIZADO) is not None:
        return NO_DISPONIBLE
    if not db.scalar(select(func.count()).select_from(PlanPrevencion)):
        return NO_DISPONIBLE
    return None


def _num(v) -> float | None:
    return None if v is None else round(float(v), 3)


def _zona_existe(db: Session, id_zona: str) -> Zona | None:
    return db.scalars(select(Zona).where(Zona.id_zona == id_zona).order_by(Zona.id)).first()


def _familia(tipo: str | None) -> str:
    t = (tipo or "").lower()
    for f in ("inundacion", "deslizamiento", "incendio"):
        if f in t:
            return "incendio_forestal" if f == "incendio" else f
    return "otro"


# ---- Herramientas ----------------------------------------------------------------------

def explicar_inmueble(db: Session, settings: Settings, *, id_inmueble: str) -> dict:
    i = db.get(Inmueble, id_inmueble.strip())
    if i is None:
        return {"error": "No existe un inmueble con ese identificador."}
    salida = {c: getattr(i, c) for c in SPEC_INMUEBLE if hasattr(i, c)}
    for c in ("distancia_cauce_m", "distancia_vegetacion_m"):  # metros enteros: no sirven para ubicar un predio
        if salida.get(c) is not None:
            salida[c] = round(salida[c])
    r = db.get(ResultadoRiesgo, i.id_inmueble)
    if r is not None and _no_vigente(db) is None:
        salida.update(puntaje=_num(r.puntaje), nivel=r.nivel, amenaza=_num(r.amenaza), vuln_fisica=_num(r.vuln_fisica))
    else:
        salida["disponible"] = False
        salida["motivo"] = "El puntaje de riesgo de este inmueble aún no se ha calculado (modelo F1)."
    return salida


def ranking_zonas(db: Session, settings: Settings, *, tipo_amenaza: str | None = None,
                  localidad: str | None = None) -> dict:
    if (m := _no_vigente(db)) is not None:
        return m
    q = (select(Inmueble.id_zona, ResultadoRiesgo.nivel, func.count(), func.sum(ResultadoRiesgo.puntaje),
                func.max(ResultadoRiesgo.puntaje), func.sum(PoblacionInmueble.num_personas))
         .join(Inmueble, Inmueble.id_inmueble == ResultadoRiesgo.id_inmueble)
         .outerjoin(PoblacionInmueble, PoblacionInmueble.id_inmueble == Inmueble.id_inmueble)
         .where(Inmueble.id_zona.is_not(None)).group_by(Inmueble.id_zona, ResultadoRiesgo.nivel))
    if tipo_amenaza:
        q = q.where(Inmueble.tipo_amenaza == tipo_amenaza)
    if localidad:
        q = q.where(func.lower(Inmueble.localidad) == localidad.lower())
    zonas: dict[str, dict] = {}
    for id_zona, nivel, n, suma, maximo, personas in db.execute(q).all():
        z = zonas.setdefault(id_zona, {"id_zona": id_zona, "inmuebles": 0, "_suma": 0.0, "_max": None,
                                       "por_nivel": {}, "_pers": 0})
        z["inmuebles"] += n
        z["_suma"] += float(suma or 0)
        z["_max"] = max([v for v in (z["_max"], maximo) if v is not None], default=None)
        z["por_nivel"][nivel or "sin_dato"] = n
        z["_pers"] += int(personas or 0)
    meta = {z.id_zona: z for z in db.scalars(select(Zona).order_by(Zona.id.desc())).all()}
    filas = []
    for id_zona, z in zonas.items():
        info = meta.get(id_zona)
        filas.append({"id_zona": id_zona, "nombre_zona": info.nombre_zona if info else None,
                      "tipo_amenaza": info.tipo_amenaza if info else None,
                      "localidad": info.localidad if info else None, "inmuebles": z["inmuebles"],
                      "puntaje_promedio": round(z["_suma"] / z["inmuebles"], 2) if z["inmuebles"] else None,
                      "puntaje_maximo": _num(z["_max"]), "por_nivel": z["por_nivel"],
                      "personas": POCOS if z["inmuebles"] < settings.MIN_PUBLIC_COUNT
                      else ocultar(z["_pers"], settings.MIN_PUBLIC_COUNT)})
    filas.sort(key=lambda f: (-(f["puntaje_promedio"] or 0), f["id_zona"]))
    return {"filtros": {"tipo_amenaza": tipo_amenaza, "localidad": localidad}, "zonas": filas[:15]}


def _pasos_plan(db: Session, settings: Settings, id_zona: str | None) -> list[dict]:
    q = select(PlanPrevencion).order_by(PlanPrevencion.orden)
    if id_zona:
        q = q.where(PlanPrevencion.id_zona == id_zona)
    minimo = settings.MIN_PUBLIC_COUNT
    # Zonas con pocos inmuebles (en el paso o en la zona entera): no se muestran conteos de personas.
    totales = dict(db.execute(select(Inmueble.id_zona, func.count()).group_by(Inmueble.id_zona)).all())

    def personas(valor, p):
        if (p.inmuebles or 0) < minimo or totales.get(p.id_zona, 0) < minimo:
            return POCOS
        return ocultar(valor, minimo)

    return [{"orden": p.orden, "id_zona": p.id_zona, "medida": p.medida, "regla": p.regla,
             "inmuebles": p.inmuebles, "personas": personas(p.personas, p),
             "personas_vulnerables": personas(p.personas_vulnerables, p),
             "criticos_antes": p.criticos_antes, "criticos_despues": p.criticos_despues,
             "costo_estimado": p.costo_estimado} for p in db.scalars(q).all()]


def plan_zona(db: Session, settings: Settings, *, id_zona: str) -> dict:
    if (m := _plan_no_vigente(db)) is not None:
        return m
    pasos = _pasos_plan(db, settings, id_zona)
    if not pasos:
        return {"id_zona": id_zona, "disponible": False, "motivo": "El plan no tiene pasos para esa zona."}
    return {"id_zona": id_zona, "pasos": pasos}


def _pct(antes: int, despues: int) -> float | None:
    return round(100 * (antes - despues) / antes, 1) if antes else None


def meta_reduccion(db: Session, settings: Settings, *, id_zona: str | None = None) -> dict:
    if (m := _plan_no_vigente(db)) is not None:
        return m
    q = select(PlanPrevencion.id_zona, func.sum(PlanPrevencion.criticos_antes),
               func.sum(PlanPrevencion.criticos_despues)).group_by(PlanPrevencion.id_zona).order_by(PlanPrevencion.id_zona)
    if id_zona:
        q = q.where(PlanPrevencion.id_zona == id_zona)
    filas = [(z, int(a or 0), int(d or 0)) for z, a, d in db.execute(q).all()]
    if not filas:
        return {"id_zona": id_zona, "disponible": False, "motivo": "El plan no tiene pasos para esa zona."}
    antes, despues = sum(f[1] for f in filas), sum(f[2] for f in filas)
    return {"id_zona": id_zona, "criticos_antes": antes, "criticos_despues": despues,
            "reduccion_pct": _pct(antes, despues),
            "por_zona": [{"id_zona": z, "criticos_antes": a, "criticos_despues": d, "reduccion_pct": _pct(a, d)}
                         for z, a, d in filas]}


POR_INMUEBLE = {"vivienda", "visita"}  # unidades que se multiplican por el número de inmuebles


def _grupo_plan(medida_costo: str) -> str:
    """Medida del plan a la que pertenece un costo unitario de referencia."""
    n = medida_costo.lower()
    if "reubic" in n:
        return "Reubicar"
    if "visita" in n:
        return "Vigilar y controlar la ocupación"
    if any(k in n for k in ("mejoramiento", "muro", "drenaje", "canaliz", "limpieza", "cortafuego", "mitigar")):
        return "Mitigar"
    return medida_costo


def costeo(db: Session, settings: Settings, *, id_zona: str, medida: str) -> dict:
    zona = _zona_existe(db, id_zona)
    if zona is None:
        return {"error": "No existe esa zona."}
    costos: dict[str, Costo] = {}
    for x in db.scalars(select(Costo).order_by(Costo.id)).all():
        costos.setdefault(x.medida.lower(), x)  # una fila por medida
    c = costos.get(medida.strip().lower())
    if c is None and _plan_no_vigente(db) is None:  # nombre de medida del plan (Reubicar, Mitigar, ...)
        fila = db.execute(select(func.sum(PlanPrevencion.inmuebles), func.sum(PlanPrevencion.costo_estimado),
                                 func.count(), func.max(PlanPrevencion.medida)).where(
            PlanPrevencion.id_zona == id_zona, func.lower(PlanPrevencion.medida) == medida.strip().lower())).one()
        if fila[2]:
            return {"id_zona": id_zona, "medida": fila[3], "inmuebles": int(fila[0] or 0),
                    "costo_total_cop": int(fila[1] or 0), "fuente": "plan de prevención"}
    if c is None:
        return {"error": "Medida desconocida.", "medidas_validas": sorted(x.medida for x in costos.values())}
    n = db.scalar(select(func.count()).select_from(Inmueble).where(Inmueble.id_zona == id_zona)) or 0
    por_inmueble = (c.unidad or "").strip().lower() in POR_INMUEBLE
    salida = {"id_zona": id_zona, "medida": c.medida, "unidad": c.unidad, "costo_unitario_cop": c.costo_unitario_cop,
              "inmuebles": n, "fuente": "costos de referencia"}
    if por_inmueble:
        salida["costo_total_cop"] = (c.costo_unitario_cop or 0) * n
        salida["fuente"] = "costo unitario por " + c.unidad + " x inmuebles de la zona"
    else:
        salida["costo_total_cop"] = None
        salida["nota"] = (f"El costo se da por {c.unidad}: requiere la cantidad (metros/hectáreas) "
                          "para calcular el total.")
    if _plan_no_vigente(db) is None:
        # El plan agrupa por medida (Reubicar, Mitigar, ...), no por el nombre del costo unitario.
        grupo = _grupo_plan(c.medida)
        fila = db.execute(select(func.sum(PlanPrevencion.inmuebles), func.sum(PlanPrevencion.costo_estimado),
                                 func.count()).where(PlanPrevencion.id_zona == id_zona,
                                                     func.lower(PlanPrevencion.medida) == grupo.lower())).one()
        if fila[2]:
            salida.update(inmuebles=int(fila[0] or 0), costo_total_cop=int(fila[1] or 0),
                          fuente=f"plan de prevención (grupo «{grupo}»)")
            salida.pop("nota", None)
            if grupo == "Mitigar" and "mejoramiento" not in c.medida.lower():
                salida["nota"] = "Es el costo del grupo Mitigar de la zona (obra colectiva y mejoramientos)."
    return salida


def _umbrales(db: Session) -> dict[str, tuple[str | None, float]]:
    """Umbral de lluvia por zona: primero el parámetro `umbrales_lluvia` (editable por el administrador) y,
    si una zona no está allí, el de la tabla zonas."""
    nombres: dict[str, str | None] = {}
    de_zonas: dict[str, float] = {}
    for z in db.scalars(select(Zona).order_by(Zona.id)).all():
        nombres.setdefault(z.id_zona, z.nombre_zona)
        if z.umbral_lluvia_mm_h is not None:
            de_zonas[z.id_zona] = min(z.umbral_lluvia_mm_h, de_zonas.get(z.id_zona, z.umbral_lluvia_mm_h))
    p = db.get(Parametro, "umbrales_lluvia")
    parametro = p.valor if p is not None and isinstance(p.valor, dict) else {}
    salida = {}
    for id_zona in nombres:
        valor = parametro.get(id_zona, de_zonas.get(id_zona))
        if isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor > 0:
            salida[id_zona] = (nombres[id_zona], float(valor))
    return salida


def alertas_lluvia(db: Session, settings: Settings, *, fecha: str | None = None) -> dict:
    if fecha:
        try:
            dia = date.fromisoformat(fecha)
        except ValueError:
            return {"error": "La fecha debe tener el formato AAAA-MM-DD."}
    else:
        ultimo = db.scalar(select(func.max(LluviaHoraria.fecha_hora)))
        if ultimo is None:
            return {"disponible": False, "motivo": "No hay datos de lluvia cargados."}
        dia = ultimo.date()
    ini, fin = datetime.combine(dia, datetime.min.time()), datetime.combine(dia, datetime.max.time())
    umbrales = _umbrales(db)
    # Máximo entre estaciones por zona y hora: así se cuentan horas de la zona, no horas-estación.
    q = (select(EstacionZona.id_zona, LluviaHoraria.fecha_hora, func.max(LluviaHoraria.lluvia_mm))
         .join(LluviaHoraria, LluviaHoraria.id_estacion == EstacionZona.id_estacion)
         .where(LluviaHoraria.fecha_hora >= ini, LluviaHoraria.fecha_hora <= fin, LluviaHoraria.lluvia_mm.is_not(None))
         .group_by(EstacionZona.id_zona, LluviaHoraria.fecha_hora))
    lluvias: dict[str, list[float]] = {}
    for id_zona, _hora, mm in db.execute(q).all():
        lluvias.setdefault(id_zona, []).append(float(mm))
    alertas = []
    for id_zona, (nombre, umbral) in umbrales.items():
        valores = lluvias.get(id_zona, [])
        if valores and max(valores) > umbral:
            alertas.append({"id_zona": id_zona, "nombre_zona": nombre, "umbral_mm_h": umbral, "max_mm_h": max(valores),
                            "horas_sobre_umbral": sum(1 for v in valores if v > umbral)})
    alertas.sort(key=lambda a: (-(a["max_mm_h"] / a["umbral_mm_h"] if a["umbral_mm_h"] else 0), a["id_zona"]))
    return {"fecha": dia.isoformat(), "zonas_evaluadas": len(umbrales), "zonas_en_alerta": alertas}


def resumen_zona(db: Session, settings: Settings, *, id_zona: str) -> dict:
    zona = _zona_existe(db, id_zona)
    if zona is None:
        return {"error": "No existe esa zona."}
    por = lambda col: {(k or "sin_dato"): n for k, n in db.execute(  # noqa: E731
        select(col, func.count()).where(Inmueble.id_zona == id_zona).group_by(col)).all()}
    familias: Counter = Counter()
    anios: Counter = Counter()
    for tipo, fecha in db.execute(select(Evento.tipo_evento, Evento.fecha).where(Evento.id_zona == id_zona)).all():
        familias[_familia(tipo)] += 1
        if fecha:
            anios[str(fecha.year)] += 1
    return {"id_zona": id_zona, "nombre_zona": zona.nombre_zona, "tipo_amenaza": zona.tipo_amenaza,
            "nivel_amenaza": zona.nivel_amenaza, "umbral_lluvia_mm_h": zona.umbral_lluvia_mm_h,
            "inmuebles": db.scalar(select(func.count()).select_from(Inmueble).where(Inmueble.id_zona == id_zona)) or 0,
            "por_estado_estructural": por(Inmueble.estado_estructural), "por_uso": por(Inmueble.uso),
            "eventos_por_familia": dict(familias), "eventos_por_anio": dict(sorted(anios.items()))}


# ---- Registro --------------------------------------------------------------------------

def _esquema(descripcion: str, props: dict, requeridos: list[str]) -> dict:
    return {"description": descripcion, "parameters": {"type": "object", "properties": props,
            "required": requeridos, "additionalProperties": False}}

_P_ZONA = {"type": "string", "pattern": _ID, "description": "Identificador de zona, por ejemplo ZD-02."}

REGISTRO: dict[str, tuple[dict, Callable[..., dict], dict]] = {
    "explicar_inmueble": (_esquema(
        "Atributos físicos y puntaje de riesgo de un inmueble (nunca datos de hogares).",
        {"id_inmueble": {"type": "string", "pattern": _ID}}, ["id_inmueble"]), explicar_inmueble, SPEC_INMUEBLE),
    "ranking_zonas": (_esquema(
        "Zonas ordenadas por puntaje promedio de riesgo, con filtros opcionales.",
        {"tipo_amenaza": {"type": "string", "maxLength": 40}, "localidad": {"type": "string", "maxLength": 100}}, []),
        ranking_zonas, SPEC_RANKING),
    "plan_zona": (_esquema("Pasos del plan de prevención de una zona.", {"id_zona": _P_ZONA}, ["id_zona"]),
                  plan_zona, SPEC_PLAN),
    "meta_reduccion": (_esquema("Inmuebles críticos antes y después del plan, de una zona o de todas.",
                                {"id_zona": _P_ZONA}, []), meta_reduccion, SPEC_META),
    "costeo": (_esquema("Costo de una medida de prevención en una zona.",
                        {"id_zona": _P_ZONA, "medida": {"type": "string", "maxLength": 60}}, ["id_zona", "medida"]),
               costeo, SPEC_COSTEO),
    "alertas_lluvia": (_esquema("Zonas cuya lluvia horaria máxima superó su umbral en una fecha (por defecto la última con datos).",
                                {"fecha": {"type": "string", "description": "AAAA-MM-DD"}}, []),
                       alertas_lluvia, SPEC_ALERTAS),
    "resumen_zona": (_esquema("Conteos físicos agregados de una zona: estado estructural, uso y eventos históricos.",
                              {"id_zona": _P_ZONA}, ["id_zona"]), resumen_zona, SPEC_RESUMEN),
}


def definiciones() -> list[dict]:
    """Herramientas en el formato `tools` de la API compatible con OpenAI."""
    return [{"type": "function", "function": {"name": n, **e}} for n, (e, _, _) in REGISTRO.items()]


class ArgumentosInvalidos(ValueError):
    pass


def validar_argumentos(nombre: str, args: Any) -> dict:
    esquema = REGISTRO[nombre][0]["parameters"]
    if not isinstance(args, dict):
        raise ArgumentosInvalidos("Los argumentos deben ser un objeto JSON.")
    props = esquema["properties"]
    for k, v in args.items():
        if k not in props:
            raise ArgumentosInvalidos(f"Argumento no permitido: {str(k)[:40]}")
        if not isinstance(v, str):
            raise ArgumentosInvalidos(f"El argumento {k} debe ser texto.")
        p = props[k]
        if len(v) > p.get("maxLength", 100) or ("pattern" in p and not re.match(p["pattern"], v)):
            raise ArgumentosInvalidos(f"El argumento {k} no es válido.")
    faltan = [r for r in esquema["required"] if r not in args]
    if faltan:
        raise ArgumentosInvalidos("Falta el argumento: " + ", ".join(faltan))
    return args


def ejecutar(nombre: str, args: Any, db: Session, settings: Settings) -> dict:
    """Valida, ejecuta y depura. Nunca lanza por errores de uso: devuelve {"error": ...} para el modelo."""
    if nombre not in REGISTRO:
        return {"error": "Herramienta desconocida.", "herramientas_validas": sorted(REGISTRO)}
    try:
        args = validar_argumentos(nombre, args)
    except ArgumentosInvalidos as exc:
        return {"error": str(exc)}
    _, funcion, spec = REGISTRO[nombre]
    return depurar(funcion(db, settings, **args), {**spec, "herramientas_validas": None})
