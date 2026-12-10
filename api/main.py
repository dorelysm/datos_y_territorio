"""Aplicación FastAPI. `create_app(settings)` permite configurar pruebas; `app` es para uvicorn."""
from __future__ import annotations

from contextlib import asynccontextmanager

import logging
import threading

from cryptography.fernet import InvalidToken
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from api import bitacora, recalculo
from api.config import ConfigError, Settings, get_settings
from api.db import crear_esquema, crear_fabrica, crear_motor
from api.modelos import Usuario
from api.rutas import admin, asistente, auth, campo, capas, ciudadano, datos, inmuebles, parametros, plan, publico, riesgo, seguimiento, usuarios, zonas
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


CSP = ("default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
RUTAS_SIN_CSP = ("/docs", "/redoc", "/docs/oauth2-redirect", "/openapi.json")  # Swagger UI y ReDoc cargan scripts, estilos y fuentes de CDN


def _montar_frontend(app: FastAPI, settings: Settings) -> None:
    """Sirve index.html y assets/ si existen. Va al final: no tapa /api, /docs ni /openapi.json."""
    carpeta = settings.carpeta_frontend
    indice = carpeta / "index.html"
    if not indice.is_file() or not (carpeta / "assets").is_dir():
        return
    app.mount("/assets", StaticFiles(directory=carpeta / "assets"), name="assets")

    def interfaz(ruta: str):
        # Solo existe un index.html fijo: ninguna parte de la ruta llega al sistema de archivos.
        if ruta.startswith("api/") or ruta == "api":
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        # Rutas desconocidas devuelven la página con 404 y la SPA muestra su pantalla de error.
        # no-cache: tras un despliegue el navegador revalida y carga el bundle nuevo (los assets llevan hash).
        return FileResponse(indice, status_code=200 if ruta in ("", "index.html") else 404,
                            headers={"Cache-Control": "no-cache"})

    app.add_api_route("/{ruta:path}", interfaz, methods=["GET", "HEAD"], include_in_schema=False)


def _canario(settings: Settings) -> None:
    """En producción: la clave de cifrado debe ser válida y poder cifrar y descifrar."""
    fernet = crear_fernet(settings)
    if descifrar(fernet, cifrar(fernet, "canario")) != "canario":
        raise ConfigError("La clave de cifrado no funciona.")


def _falta_recalcular(fabrica) -> bool:
    """True si hay inmuebles cargados pero faltan los resultados del modelo o el plan, o están marcados
    como desactualizados (p. ej. tras un despliegue nuevo o una carga sin recálculo)."""
    from sqlalchemy import func, select

    from api import modelos as m
    from api.carga import CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO
    from pipeline.plan import CLAVE_PLAN_META, VERSION_RESUMEN
    with fabrica() as db:
        if not db.scalar(select(func.count()).select_from(m.Inmueble)):
            return False
        sin_resultados = not db.scalar(select(func.count()).select_from(m.ResultadoRiesgo))
        sin_plan = not db.scalar(select(func.count()).select_from(m.PlanPrevencion))
        claves = {CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO, "plan_inmuebles"}
        presentes = set(db.scalars(select(m.Parametro.clave).where(m.Parametro.clave.in_(claves))))
        meta = db.get(m.Parametro, CLAVE_PLAN_META)
        if meta is not None and isinstance(meta.valor, dict) and meta.valor.get("version", 1) < VERSION_RESUMEN:
            return True  # resumen guardado con un formato anterior
        marcado = bool(presentes & {CLAVE_DESACTUALIZADO, CLAVE_PLAN_DESACTUALIZADO})
        return sin_resultados or sin_plan or marcado or "plan_inmuebles" not in presentes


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
            # Modelo y plan al arrancar si faltan (despliegue nuevo): en un hilo, para no retrasar el arranque
            # ni el healthcheck. recalculo.ejecutar no propaga errores y usa su propio cerrojo.
            try:
                if _falta_recalcular(fabrica):
                    threading.Thread(target=recalculo.ejecutar, args=("arranque",), daemon=True).start()
            except Exception:
                logger.exception("No se pudo comprobar si hace falta recalcular al arrancar")
        yield
        motor.dispose()

    # En producción no se publica la documentación interactiva (/docs, /redoc, /openapi.json).
    docs = {} if not settings.es_prod else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    app = FastAPI(title="Territorio Previene API", version="0.1.0", lifespan=ciclo,
                  description="API de prevención del riesgo. Cada endpoint indica en su descripción el rol que exige.",
                  **docs)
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

    @app.middleware("http")
    async def cabeceras_seguridad(request: Request, call_next):
        respuesta = await call_next(request)
        ruta = request.url.path
        if ruta not in RUTAS_SIN_CSP:
            respuesta.headers["Content-Security-Policy"] = CSP
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Referrer-Policy"] = "same-origin"
        if settings.es_prod:  # en producción solo se sirve por HTTPS (Railway termina TLS en su borde)
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
        return respuesta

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
    for modulo in (auth, inmuebles, zonas, plan, publico, capas, admin, usuarios, seguimiento, datos, parametros, asistente, riesgo):
        app.include_router(modulo.router)
    for router in (ciudadano.router, ciudadano.router_registro, ciudadano.router_admin):
        app.include_router(router)
    app.include_router(campo.router_asignaciones)
    app.include_router(campo.router)

    @app.get("/api/salud", tags=["salud"],
             description="Rol requerido: ninguno. Indica si la API responde y llega a la base de datos "
                         "(lo usa el healthcheck de Railway).")
    def salud():
        try:
            with motor.connect() as con:
                con.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - el detalle se registra, no se expone
            logger.exception("La base de datos no responde")
            return JSONResponse({"estado": "sin base de datos"}, status_code=503)
        return {"estado": "ok"}

    _montar_frontend(app, settings)
    return app


def __getattr__(nombre: str):
    """`api.main:app` (uvicorn) se construye al pedirlo; importar el módulo ya no lee el entorno."""
    if nombre == "app":
        return create_app()
    raise AttributeError(nombre)
