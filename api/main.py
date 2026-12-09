"""Aplicación FastAPI. `create_app(settings)` permite configurar pruebas; `app` es para uvicorn."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from api import bitacora
from api.config import Settings, get_settings
from api.db import crear_esquema, crear_fabrica, crear_motor
from api.modelos import Usuario
from api.rutas import admin, auth, capas, datos, inmuebles, parametros, plan, publico, seguimiento, usuarios, zonas
from api.seguridad import hashear_clave


def crear_admin_inicial(fabrica, settings: Settings) -> bool:
    """Crea el administrador inicial desde el entorno si no existe. Devuelve True si lo creó."""
    if not settings.ADMIN_PASSWORD:
        return False
    with fabrica() as db:
        if db.scalar(select(Usuario).where(Usuario.username == settings.ADMIN_USERNAME)):
            return False
        db.add(Usuario(username=settings.ADMIN_USERNAME, rol="administrador",
                       password_hash=hashear_clave(settings.ADMIN_PASSWORD)))
        db.commit()
        return True


def create_app(settings: Settings | None = None, *, crear_en_arranque: bool = True) -> FastAPI:
    """Fábrica. Con crear_en_arranque=False no toca la base al iniciar (útil para pruebas)."""
    settings = settings or get_settings()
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
    if settings.origenes_cors:
        app.add_middleware(CORSMiddleware, allow_origins=settings.origenes_cors, allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                           allow_headers=["Content-Type", "X-CSRF-Token"])
    for modulo in (auth, inmuebles, zonas, plan, publico, capas, admin, usuarios, seguimiento, datos, parametros):
        app.include_router(modulo.router)
    return app


app = create_app()
