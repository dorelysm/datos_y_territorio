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


def crear_fabrica(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """Dependencia: una sesión por petición (sobrescribible en pruebas)."""
    with request.app.state.fabrica() as sesion:
        yield sesion
