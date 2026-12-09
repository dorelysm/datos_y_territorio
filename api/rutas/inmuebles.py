"""Inmuebles (atributos físicos y totales de población). Sin datos de hogares."""
from __future__ import annotations

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.esquemas import InmuebleBasico, InmuebleDetalle, PaginaInmuebles, PoblacionSalida
from api.modelos import Inmueble, PoblacionInmueble, Usuario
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


def _con_coords(inm: Inmueble, lat: float | None, lon: float | None, esquema=InmuebleBasico):
    salida = esquema.model_validate(inm)
    salida.latitud, salida.longitud = lat, lon
    return salida


@router.get("", response_model=PaginaInmuebles, summary="Listar inmuebles",
            description="Rol requerido: analista o administrador. Atributos físicos paginados; "
            "no incluye datos de hogares.")
def listar(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
           barrio: str | None = None, id_zona: str | None = None,
           nivel_amenaza: str | None = None, tipo_amenaza: str | None = None):
    filtros = []
    for columna, valor in ((Inmueble.barrio, barrio), (Inmueble.id_zona, id_zona),
                           (Inmueble.nivel_amenaza, nivel_amenaza), (Inmueble.tipo_amenaza, tipo_amenaza)):
        if valor:
            filtros.append(columna == valor)
    total = db.scalar(select(func.count()).select_from(Inmueble).where(*filtros)) or 0
    filas = db.execute(
        select(Inmueble, func.ST_Y(Inmueble.geom), func.ST_X(Inmueble.geom))
        .where(*filtros).order_by(Inmueble.id_inmueble).limit(limit).offset(offset)).all()
    return PaginaInmuebles(total=total, limit=limit, offset=offset,
                           items=[_con_coords(i, lat, lon) for i, lat, lon in filas])


@router.get("/{id_inmueble}", response_model=InmuebleDetalle, summary="Detalle de un inmueble",
            description="Rol requerido: analista o administrador. Incluye los totales de población "
            "del inmueble; los datos de hogares no se exponen. Cada consulta queda en la bitácora.")
def detalle(id_inmueble: str, request: Request, db: Session = Depends(get_db),
            usuario: Usuario = Depends(requiere_rol("analista", "administrador")),
            settings: Settings = Depends(get_settings_app), fernet: Fernet = Depends(get_fernet)):
    fila = db.execute(
        select(Inmueble, func.ST_Y(Inmueble.geom), func.ST_X(Inmueble.geom))
        .where(Inmueble.id_inmueble == id_inmueble)).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Inmueble no encontrado.")
    salida = _con_coords(*fila, esquema=InmuebleDetalle)
    pob = db.get(PoblacionInmueble, id_inmueble)
    bitacora.registrar(db, "consulta_inmueble_poblacion", usuario_id=usuario.id, objeto=id_inmueble,
                       ip=ip_cliente(request, settings))
    db.commit()
    salida.poblacion = _poblacion(pob, fernet) if pob else None
    return salida
