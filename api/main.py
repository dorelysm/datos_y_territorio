"""Aplicación FastAPI. `create_app(settings)` permite configurar pruebas; `app` es para uvicorn."""
from __future__ import annotations

from contextlib import asynccontextmanager

import logging

from cryptography.fernet import InvalidToken
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from api import bitacora
from api.config import ConfigError, Settings, get_settings
from api.db import crear_esquema, crear_fabrica, crear_motor
from api.modelos import Usuario
from api.rutas import admin, auth, campo, capas, datos, inmuebles, parametros, plan, publico, seguimiento, usuarios, zonas
from api.seguridad import cifrar, crear_fernet, descifrar, hashear_clave

logger = logging.getLogger(__name__)


def crear_admin_inicial(fabrica, settings: Settings) -> bool:
    """Crea el administrador inicial desde el entorno si no existe. Devuelve True si lo creó."""
    if not settings.ADMIN_PASSWORD:
        return False
    with fabrica() as db:
        nombre = settings.ADMIN_USERNAME.strip().lower()
        if db.scalar(select(Usuario).where(func.lower(Usuario.username) == nombre)):
            return False
        db.add(Usuario(username=nombre, rol="administrador",
                       password_hash=hashear_clave(settings.ADMIN_PASSWORD)))
        try:
            db.commit()
        except IntegrityError:  # otro proceso lo creó a la vez
            db.rollback()
            return False
        return True


MAX_CARGA_BYTES = 150 * 1024 * 1024  # tope de todo el cuerpo de POST /api/admin/datos (7 archivos de 20 MB)


def _canario(settings: Settings) -> None:
    """En producción: la clave de cifrado debe ser válida y poder cifrar y descifrar."""
    fernet = crear_fernet(settings)
    if descifrar(fernet, cifrar(fernet, "canario")) != "canario":
        raise ConfigError("La clave de cifrado no funciona.")


def create_app(settings: Settings | None = None, *, crear_en_arranque: bool = True) -> FastAPI:
    """Fábrica. Con crear_en_arranque=False no toca la base al iniciar (útil para pruebas).

    Ejecutar:  uvicorn api.main:create_app --factory
    (`api.main:app` también funciona: `app` se crea al pedirlo, no al importar el módulo.)"""
    settings = settings or get_settings()
    if settings.es_prod:
        _canario(settings)
    motor = crear_motor(settings)
    fabrica = crear_fabrica(motor)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        if crear_en_arranque:
            crear_esquema(motor)
            crear_admin_inicial(fabrica, settings)
            bitacora.purgar(fabrica)
        yield
        motor.dispose()

    app = FastAPI(title="Territorio Previene API", version="0.1.0", lifespan=ciclo,
                  description="API de prevención del riesgo. Cada endpoint indica en su descripción el rol que exige.")
    app.state.settings, app.state.motor, app.state.fabrica = settings, motor, fabrica

    @app.middleware("http")
    async def limitar_carga(request: Request, call_next):
        """Rechaza cargas gigantes antes de leer el cuerpo: exige Content-Length y un máximo de 150 MB."""
        if request.method == "POST" and request.url.path == "/api/admin/datos":
            largo = request.headers.get("content-length")
            if largo is None or not largo.isdigit():
                return JSONResponse({"detail": "Falta la cabecera Content-Length."}, status_code=411)
            if int(largo) > MAX_CARGA_BYTES:
                return JSONResponse({"detail": "La carga supera el máximo de 150 MB."}, status_code=413)
        return await call_next(request)

    @app.exception_handler(ConfigError)
    @app.exception_handler(InvalidToken)
    async def error_de_configuracion(request: Request, exc: Exception):
        logger.error("Error de configuración o de cifrado: %s", type(exc).__name__)
        return JSONResponse({"detail": "Servicio no disponible por un problema de configuración. "
                                       "Avisa al administrador."}, status_code=503)

    if settings.origenes_cors:
        app.add_middleware(CORSMiddleware, allow_origins=settings.origenes_cors, allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                           allow_headers=["Content-Type", "X-CSRF-Token"])
    for modulo in (auth, inmuebles, zonas, plan, publico, capas, admin, usuarios, seguimiento, datos, parametros):
        app.include_router(modulo.router)
    app.include_router(campo.router_asignaciones)
    app.include_router(campo.router)
    return app


def __getattr__(nombre: str):
    """`api.main:app` (uvicorn) se construye al pedirlo; importar el módulo ya no lee el entorno."""
    if nombre == "app":
        return create_app()
    raise AttributeError(nombre)
