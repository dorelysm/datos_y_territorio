"""Endpoints públicos (sin sesión): agregados con conteos ocultos y consulta por dirección."""
from __future__ import annotations

import re
import unicodedata
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.modelos import ConsultaDireccion, Inmueble, PoblacionInmueble, ahora
from api.privacidad import ocultar
from api.recomendaciones import recomendaciones
from api.seguridad import get_settings_app, huella, ip_cliente

router = APIRouter(prefix="/api/publico", tags=["público"])

ORDEN_NIVEL = {"alta": 3, "media": 2, "baja": 1}
MENSAJE_NO_ENCONTRADA = ("No encontramos esa dirección ni un barrio reconocido en el texto. "
                         "Revisa la escritura o escribe el nombre de tu barrio. En emergencia, llama al 123.")


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes ni ñ, espacios colapsados."""
    base = unicodedata.normalize("NFD", texto.lower().replace("ñ", "n"))
    sin_marcas = "".join(c for c in base if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin_marcas).strip()


def _sql_normalizado(columna):
    return func.regexp_replace(
        func.translate(func.lower(columna), "áéíóúüñ", "aeiouun"), r"\s+", " ", "g")


def _agregados(db: Session, claves: list, settings: Settings) -> list[dict[str, Any]]:
    filas = db.execute(
        select(*claves, func.count(func.distinct(Inmueble.id_inmueble)),
               func.coalesce(func.sum(PoblacionInmueble.num_personas), 0),
               func.coalesce(func.sum(PoblacionInmueble.num_hogares), 0))
        .select_from(Inmueble).outerjoin(PoblacionInmueble, PoblacionInmueble.id_inmueble == Inmueble.id_inmueble)
        .group_by(*claves).order_by(*claves)).all()
    minimo = settings.MIN_PUBLIC_COUNT
    nombres = [c.key for c in claves]
    return [{**dict(zip(nombres, f[:len(nombres)])),
             "inmuebles": ocultar(f[-3], minimo), "personas": ocultar(f[-2], minimo),
             "hogares": ocultar(f[-1], minimo)} for f in filas]


@router.get("/zonas", summary="Agregados públicos por zona",
            description="Rol requerido: ninguno (público). Conteos de inmuebles, personas y hogares por zona, "
            "tipo y nivel de amenaza; los conteos menores que MIN_PUBLIC_COUNT salen como «menos de N». "
            "Sin coordenadas de inmuebles ni datos de hogares.")
def zonas(db: Session = Depends(get_db), settings: Settings = Depends(get_settings_app)):
    return _agregados(db, [Inmueble.id_zona, Inmueble.tipo_amenaza, Inmueble.nivel_amenaza], settings)


@router.get("/barrios", summary="Agregados públicos por barrio",
            description="Rol requerido: ninguno (público). Conteos por barrio, tipo y nivel de amenaza; los "
            "conteos menores que MIN_PUBLIC_COUNT salen como «menos de N».")
def barrios(db: Session = Depends(get_db), settings: Settings = Depends(get_settings_app)):
    return _agregados(db, [Inmueble.barrio, Inmueble.tipo_amenaza, Inmueble.nivel_amenaza], settings)


def _limitar(db: Session, ip: str, settings: Settings) -> None:
    desde = ahora() - timedelta(hours=1)
    donde = (ConsultaDireccion.ip == ip, ConsultaDireccion.fecha > desde)
    n = db.scalar(select(func.count()).select_from(ConsultaDireccion).where(*donde)) or 0
    if n >= settings.ADDRESS_SEARCH_LIMIT_PER_HOUR:
        primero = db.scalar(select(func.min(ConsultaDireccion.fecha)).where(*donde))
        espera = max(1, int((primero + timedelta(hours=1) - ahora()).total_seconds())) if primero else 3600
        raise HTTPException(
            status_code=429, headers={"Retry-After": str(espera)},
            detail=f"Hiciste demasiadas consultas. Espera {-(-espera // 60)} minuto(s) antes de volver a intentarlo.")
    db.add(ConsultaDireccion(ip=ip))
    db.commit()


def _barrio_en_texto(db: Session, texto_norm: str) -> str | None:
    # Los nombres más largos primero: «Santa Inés» debe ganarle a un barrio llamado «Inés».
    candidatos = sorted((b for b in db.scalars(select(Inmueble.barrio).distinct()).all() if b),
                        key=lambda b: (-len(b), b))
    for barrio in candidatos:
        if re.search(rf"(?<!\w){re.escape(normalizar(barrio))}(?!\w)", texto_norm):
            return barrio
    return None


@router.get("/consulta", summary="Consulta ciudadana por dirección",
            description="Rol requerido: ninguno (público). Devuelve solo nivel y tipo de amenaza y "
            "recomendaciones. Si la dirección no se encuentra pero el texto nombra un barrio, devuelve el "
            "agregado del barrio. Límite ADDRESS_SEARCH_LIMIT_PER_HOUR por IP (429 con Retry-After). "
            "Cada consulta queda en la bitácora.")
def consulta(request: Request, direccion: str = Query(..., min_length=3, max_length=200),
             db: Session = Depends(get_db), settings: Settings = Depends(get_settings_app)):
    ip = ip_cliente(request, settings)
    _limitar(db, ip, settings)
    texto = normalizar(direccion)
    norm_col = _sql_normalizado(Inmueble.direccion_aprox)
    columnas = (Inmueble.id_inmueble, Inmueble.tipo_amenaza, Inmueble.nivel_amenaza, norm_col)
    filas = db.execute(select(*columnas).where(norm_col == texto)).all()
    if not filas and len(texto) >= 5:
        # coincidencia parcial: solo se acepta si todas las filas son de una misma dirección
        parciales = db.execute(select(*columnas).where(norm_col.contains(texto, autoescape=True))).all()
        filas = parciales if len({f[3] for f in parciales}) == 1 else []
    objeto = "ninguno"
    if filas:
        # varias filas con la misma dirección: se informa la de mayor nivel de amenaza
        objeto, tipo, nivel, _ = max(filas, key=lambda f: (ORDEN_NIVEL.get(f[2], 0), f[0]))
        resultado = {"encontrada": True, "alcance": "direccion", "tipo_amenaza": tipo, "nivel_amenaza": nivel,
                     "recomendaciones": recomendaciones(tipo, nivel)}
    elif (barrio := _barrio_en_texto(db, texto)) is not None:
        objeto = barrio
        conteos = db.execute(select(Inmueble.tipo_amenaza, Inmueble.nivel_amenaza, func.count())
                             .where(Inmueble.barrio == barrio)
                             .group_by(Inmueble.tipo_amenaza, Inmueble.nivel_amenaza)).all()
        peor = max(conteos, key=lambda c: (ORDEN_NIVEL.get(c[1], 0), c[2]), default=(None, None, 0))
        resultado = {"encontrada": False, "alcance": "barrio", "barrio": barrio,
                     "mensaje": "No encontramos la dirección exacta; este es el resumen de tu barrio.",
                     "tipo_amenaza": peor[0], "nivel_amenaza": peor[1],
                     "resumen_barrio": [{"tipo_amenaza": t, "nivel_amenaza": n,
                                         "inmuebles": ocultar(c, settings.MIN_PUBLIC_COUNT)}
                                        for t, n, c in conteos],
                     "recomendaciones": recomendaciones(peor[0], peor[1])}
    else:
        resultado = {"encontrada": False, "alcance": "ninguno", "mensaje": MENSAJE_NO_ENCONTRADA,
                     "recomendaciones": recomendaciones(None, None)}
    # Se guarda el destino resuelto y una huella HMAC del texto normalizado, nunca el texto escrito.
    bitacora.registrar(db, "consulta_direccion", objeto=objeto, ip=ip,
                       detalle=f"alcance={resultado['alcance']}; huella={huella(settings, texto)}")
    db.commit()
    return resultado
