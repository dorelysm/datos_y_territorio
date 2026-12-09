"""Motor y sesión de SQLAlchemy."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from api.config import Settings


class Base(DeclarativeBase):
    pass


def crear_motor(settings: Settings) -> Engine:
    return create_engine(settings.url_sqlalchemy, pool_pre_ping=True)


def crear_esquema(motor: Engine) -> None:
    """Activa PostGIS y crea las tablas que falten."""
    from api import modelos  # noqa: F401  (registra las tablas)

    with motor.begin() as con:
        con.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Base.metadata.create_all(motor)
    _migrar(motor)


def _migrar(motor: Engine) -> None:
    """Ajustes idempotentes para bases creadas con versiones anteriores del esquema."""
    with motor.begin() as con:
        # La composición vulnerable de poblacion_inmueble pasó a columnas cifradas.
        for col in ("menores_5", "adultos_mayores", "personas_discapacidad"):
            con.execute(text(f"ALTER TABLE poblacion_inmueble ADD COLUMN IF NOT EXISTS {col}_cifrado BYTEA"))
            con.execute(text(f"ALTER TABLE poblacion_inmueble DROP COLUMN IF EXISTS {col}"))
        con.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_usuarios_username_lower "
                         "ON usuarios (lower(username))"))


def crear_fabrica(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """Dependencia: una sesión por petición (sobrescribible en pruebas)."""
    with request.app.state.fabrica() as sesion:
        yield sesion
