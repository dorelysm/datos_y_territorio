"""Inmuebles (atributos físicos y totales de población). Sin datos de hogares."""
from __future__ import annotations

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.carga import CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO
from api.esquemas import FiltrosInmuebles, InmuebleBasico, InmuebleDetalle, PaginaInmuebles, PoblacionSalida
from api.modelos import Inmueble, Parametro, PoblacionInmueble, ResultadoRiesgo, Usuario
from api.rutas.capas import _componente, _lista
from api.seguridad import descifrar, get_fernet, get_settings_app, ip_cliente, requiere_rol

router = APIRouter(prefix="/api/inmuebles", tags=["inmuebles"],
                   dependencies=[Depends(requiere_rol("analista", "administrador"))])


def _poblacion(pob: PoblacionInmueble, fernet: Fernet) -> PoblacionSalida:
    """Descifra la composición vulnerable (menores, mayores, discapacidad) para la respuesta."""
    def entero(dato):
        texto = descifrar(fernet, dato)
        return int(texto) if texto is not None else None
    return PoblacionSalida(
        num_hogares=pob.num_hogares, num_personas=pob.num_personas,
        menores_5=entero(pob.menores_5_cifrado), adultos_mayores=entero(pob.adultos_mayores_cifrado),
        personas_discapacidad=entero(pob.personas_discapacidad_cifrado))


def _poblacion(pob: PoblacionInmueble, fernet: Fernet) -> PoblacionSalida:
    """Descifra la composición vulnerable (menores, mayores, discapacidad) para la respuesta."""
    def entero(dato):
        texto = descifrar(fernet, dato)
        return int(texto) if texto is not None else None
    return PoblacionSalida(
        num_hogares=pob.num_hogares, num_personas=pob.num_personas,
        menores_5=entero(pob.menores_5_cifrado), adultos_mayores=entero(pob.adultos_mayores_cifrado),
        personas_discapacidad=entero(pob.personas_discapacidad_cifrado))


ORDEN_NIVEL = ["crítico", "alto", "medio", "bajo"]


def _vigente(db: Session) -> tuple[bool, bool]:
    """(modelo vigente, plan vigente): tras una carga de datos los resultados quedan obsoletos y no se muestran."""
    modelo = db.get(Parametro, CLAVE_DESACTUALIZADO) is None
    return modelo, modelo and db.get(Parametro, CLAVE_PLAN_DESACTUALIZADO) is None


def _plan_por_inmueble(db: Session, plan_ok: bool) -> dict:
    fila = db.get(Parametro, "plan_inmuebles") if plan_ok else None
    return fila.valor if fila is not None and isinstance(fila.valor, dict) else {}


def _con_riesgo(inm: Inmueble, lat, lon, res: ResultadoRiesgo | None, plan: dict, esquema=InmuebleBasico):
    salida = esquema.model_validate(inm)
    salida.latitud, salida.longitud = lat, lon
    if res is not None:
        salida.puntaje = None if res.puntaje is None else round(res.puntaje, 1)
        salida.nivel_riesgo, salida.posicion = res.nivel, res.posicion
    p = plan.get(inm.id_inmueble)
    if p:
        salida.regla_id, salida.medida = p[0], p[1]
    return salida


def _escapar_like(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/filtros", response_model=FiltrosInmuebles, summary="Valores para filtrar inmuebles",
            description="Rol requerido: analista o administrador. Localidades, barrios, zonas, tipos de amenaza "
            "y niveles de riesgo presentes en los datos.")
def filtros(db: Session = Depends(get_db)):
    def distintos(col):
        return [v for v in db.scalars(select(col).where(col.is_not(None)).distinct().order_by(col)).all() if v]
    modelo_ok, _ = _vigente(db)
    niveles = set(distintos(ResultadoRiesgo.nivel)) if modelo_ok else set()
    return FiltrosInmuebles(
        localidades=distintos(Inmueble.localidad), barrios=distintos(Inmueble.barrio), zonas=distintos(Inmueble.id_zona),
        tipos_amenaza=distintos(Inmueble.tipo_amenaza),
        niveles_riesgo=[n for n in ORDEN_NIVEL if n in niveles] + sorted(niveles - set(ORDEN_NIVEL)))


@router.get("", response_model=PaginaInmuebles, summary="Listar inmuebles",
            description="Rol requerido: analista o administrador. Atributos físicos paginados con el puntaje, "
            "nivel, posición y medida del plan cuando el modelo y el plan están vigentes; no incluye datos de "
            "hogares. orden=posicion ordena del mayor riesgo (posición 1) al menor; q busca en la dirección.")
def listar(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
           barrio: str | None = None, id_zona: str | None = None, localidad: str | None = None,
           nivel_amenaza: str | None = None, tipo_amenaza: str | None = None,
           nivel_riesgo: str | None = None, q: str | None = Query(None, max_length=100),
           orden: str = Query("id", pattern="^(id|posicion)$")):
    modelo_ok, plan_ok = _vigente(db)
    filtros_sql = []
    for columna, valor in ((Inmueble.barrio, barrio), (Inmueble.id_zona, id_zona), (Inmueble.localidad, localidad),
                           (Inmueble.nivel_amenaza, nivel_amenaza), (Inmueble.tipo_amenaza, tipo_amenaza)):
        if valor:
            filtros_sql.append(columna == valor)
    if nivel_riesgo and modelo_ok:
        filtros_sql.append(ResultadoRiesgo.nivel == nivel_riesgo)
    if q and q.strip():
        filtros_sql.append(Inmueble.direccion_aprox.ilike(f"%{_escapar_like(q.strip())}%", escape="\\"))
    unir = Inmueble.id_inmueble == ResultadoRiesgo.id_inmueble
    total = db.scalar(select(func.count()).select_from(Inmueble).outerjoin(ResultadoRiesgo, unir)
                      .where(*filtros_sql)) or 0
    por = ((ResultadoRiesgo.posicion.asc().nulls_last(), Inmueble.id_inmueble)
           if orden == "posicion" and modelo_ok else (Inmueble.id_inmueble,))
    filas = db.execute(
        select(Inmueble, func.ST_Y(Inmueble.geom), func.ST_X(Inmueble.geom), ResultadoRiesgo)
        .outerjoin(ResultadoRiesgo, unir).where(*filtros_sql).order_by(*por).limit(limit).offset(offset)).all()
    plan = _plan_por_inmueble(db, plan_ok)
    return PaginaInmuebles(total=total, limit=limit, offset=offset, items=[
        _con_riesgo(i, lat, lon, r if modelo_ok else None, plan) for i, lat, lon, r in filas])


@router.get("/{id_inmueble}", response_model=InmuebleDetalle, summary="Detalle de un inmueble",
            description="Rol requerido: analista o administrador. Incluye los totales de población "
            "del inmueble, el riesgo (componentes 0 a 100, variables que más pesan) y la medida del plan; "
            "los datos de hogares no se exponen. Cada consulta queda en la bitácora.")
def detalle(id_inmueble: str, request: Request, db: Session = Depends(get_db),
            usuario: Usuario = Depends(requiere_rol("analista", "administrador")),
            settings: Settings = Depends(get_settings_app), fernet: Fernet = Depends(get_fernet)):
    fila = db.execute(
        select(Inmueble, func.ST_Y(Inmueble.geom), func.ST_X(Inmueble.geom), ResultadoRiesgo)
        .outerjoin(ResultadoRiesgo, Inmueble.id_inmueble == ResultadoRiesgo.id_inmueble)
        .where(Inmueble.id_inmueble == id_inmueble)).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Inmueble no encontrado.")
    inm, lat, lon, res = fila
    modelo_ok, plan_ok = _vigente(db)
    plan = _plan_por_inmueble(db, plan_ok)
    salida = _con_riesgo(inm, lat, lon, res if modelo_ok else None, plan, esquema=InmuebleDetalle)
    if res is not None and modelo_ok:
        salida.amenaza, salida.vuln_fisica = _componente(res.amenaza), _componente(res.vuln_fisica)
        salida.vuln_social, salida.exposicion = _componente(res.vuln_social), _componente(res.exposicion)
        salida.top_variables = _lista(res.top_variables)
    p = plan.get(id_inmueble)
    if p:
        salida.nivel_despues, salida.puntaje_despues = p[2], p[3]
        meta = db.get(Parametro, "plan_meta")
        regla = ((meta.valor or {}).get("reglas") or {}).get(p[0]) if meta is not None else None
        salida.regla_texto = regla.get("texto") if isinstance(regla, dict) else None
    pob = db.get(PoblacionInmueble, id_inmueble)
    bitacora.registrar(db, "consulta_inmueble_poblacion", usuario_id=usuario.id, objeto=id_inmueble,
                       ip=ip_cliente(request, settings))
    db.commit()
    salida.poblacion = _poblacion(pob, fernet) if pob else None
    return salida
