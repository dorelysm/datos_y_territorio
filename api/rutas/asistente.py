"""Atlas, el asistente del analista (F6): preguntas en lenguaje natural resueltas con herramientas sobre la API."""
from __future__ import annotations

import math
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import bitacora
from api.asistente import atlas
from api.asistente.cliente import MSG_NO_DISPONIBLE, ServicioNoDisponible
from api.config import Settings
from api.db import get_db
from api.modelos import Bitacora, Usuario, ahora
from api.seguridad import get_settings_app, ip_cliente, requiere_rol

router = APIRouter(prefix="/api/asistente", tags=["asistente"])
ACCION = "asistente.pregunta"


class Pregunta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pregunta: str = Field(min_length=1, max_length=500)


class HerramientaUsada(BaseModel):
    nombre: str
    argumentos: dict
    resultado: dict


class Respuesta(BaseModel):
    respuesta: str
    herramientas: list[HerramientaUsada]
    modelo: str
    duracion_ms: int


def _limitar(db: Session, usuario: Usuario, settings: Settings) -> None:
    """Límite por usuario contando entradas de la bitácora (válido con varios procesos)."""
    for ventana, tope in ((timedelta(minutes=1), settings.ATLAS_LIMIT_PER_MINUTE),
                          (timedelta(hours=1), settings.ATLAS_LIMIT_PER_HOUR)):
        donde = (Bitacora.accion == ACCION, Bitacora.usuario_id == usuario.id, Bitacora.fecha > ahora() - ventana)
        if (db.scalar(select(func.count()).select_from(Bitacora).where(*donde)) or 0) >= tope:
            # Segundos hasta que la entrada contada más antigua salga de la ventana.
            primera = db.scalar(select(func.min(Bitacora.fecha)).where(*donde))
            espera = max(1, math.ceil((primera + ventana - ahora()).total_seconds())) if primera else int(ventana.total_seconds())
            raise HTTPException(status_code=429, headers={"Retry-After": str(espera)},
                                detail="Hiciste demasiadas preguntas a Atlas. Espera un momento e inténtalo de nuevo.")


@router.post("/preguntar", response_model=Respuesta, summary="Preguntar a Atlas",
             description="Rol requerido: analista o administrador. Exige X-CSRF-Token. Atlas consulta herramientas "
             "(solo datos físicos y agregados) y responde con el servidor QVAC de la organización; la respuesta "
             "incluye las herramientas usadas y los datos que devolvieron. 503 si QVAC no está disponible o está ocupado, 504 si "
             "tarda demasiado, 429 si se supera el límite por usuario. En la bitácora solo se guardan metadatos.")
def preguntar(datos: Pregunta, request: Request, db: Session = Depends(get_db),
              usuario: Usuario = Depends(requiere_rol("analista", "administrador")),
              settings: Settings = Depends(get_settings_app)):
    if not settings.qvac_configurado:
        raise HTTPException(status_code=503, detail=MSG_NO_DISPONIBLE)
    _limitar(db, usuario, settings)
    # El intento se registra antes de llamar a QVAC (también cuenta para el límite). Sin el texto de la pregunta.
    bitacora.registrar(db, ACCION, usuario_id=usuario.id, ip=ip_cliente(request, settings),
                       detalle=f"longitud={len(datos.pregunta)}")
    db.commit()
    transporte = getattr(request.app.state, "transporte_qvac", None)  # solo para pruebas
    try:
        # La sesión de la petición ya confirmó (no retiene conexión); cada herramienta abre una sesión propia y corta.
        return atlas.preguntar(datos.pregunta.strip(), None, settings, transporte, request.app.state.fabrica)
    except ServicioNoDisponible as exc:
        raise HTTPException(status_code=504 if exc.tiempo_agotado else 503, detail=exc.mensaje) from None
