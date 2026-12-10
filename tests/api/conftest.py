"""Fixtures de la API: base territorio_test, datos cargados y un usuario por rol.

Nunca lee el .env del desarrollador: se desactiva env_file antes de importar api.main.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PROCESADOS = RAIZ / "data" / "processed"
URL_PRUEBAS = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://territorio:territorio_dev@localhost:5435/territorio_test")
CLAVE_CIFRADO = None  # se genera en la fixture de settings

# El import de api.main crea una app a nivel de módulo desde el entorno: se aísla de .env y de la BD real.
from api.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None
os.environ.update({
    "ENTORNO": "dev", "DATABASE_URL": URL_PRUEBAS, "SECRET_KEY": secrets.token_urlsafe(32),
})

from cryptography.fernet import Fernet  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

CLAVES = {"administrador": "Adm1n-clave-de-prueba!", "analista": "Analista-clave-prueba!",
          "tecnico": "Tecnico-clave-prueba!"}
USUARIOS = {rol: f"u_{rol}" for rol in CLAVES}


@pytest.fixture(scope="session")
def settings():
    return Settings(ENTORNO="dev", DATABASE_URL=URL_PRUEBAS, SECRET_KEY=secrets.token_urlsafe(48),
                    DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
                    ADMIN_USERNAME="admin_prueba", ADMIN_PASSWORD=CLAVES["administrador"])


@pytest.fixture(scope="session")
def motor(settings):
    eng = create_engine(settings.url_sqlalchemy, pool_pre_ping=True)
    try:
        with eng.connect() as con:
            con.execute(text("SELECT 1"))
    except Exception as exc:  # BD no disponible
        pytest.skip(f"Base de pruebas inaccesible ({type(exc).__name__}); levanta territorio_db en el puerto 5435.")
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def datos_cargados(settings, motor):
    """Esquema limpio + carga de data/processed + un usuario por rol. Devuelve los conteos de la carga."""
    from api.carga import cargar
    from api.db import Base, crear_esquema
    from api.modelos import Usuario, ahora
    from api.seguridad import hashear_clave

    if not (PROCESADOS / "hogares_limpios.csv").exists():
        subprocess.run([sys.executable, "-m", "pipeline.limpieza", "--sin-docs"], cwd=RAIZ, check=True)
    import api.modelos  # noqa: F401
    with motor.begin() as con:
        con.execute(text("DROP SCHEMA public CASCADE"))
        con.execute(text("CREATE SCHEMA public"))
    crear_esquema(motor)
    fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    with fabrica() as db:
        conteos = cargar(db, settings, PROCESADOS, origen="pruebas")
        for rol, nombre in USUARIOS.items():
            # Por defecto con el aviso de privacidad aceptado (NFR-016); ver la fixture `sin_aviso`.
            db.add(Usuario(username=nombre, rol=rol, password_hash=hashear_clave(CLAVES[rol]),
                           aviso_aceptado_en=ahora()))
        db.commit()
    return conteos


@pytest.fixture(scope="session")
def fabrica(motor, datos_cargados):
    return sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


@pytest.fixture(scope="session")
def app(settings, datos_cargados):
    from api.main import create_app
    return create_app(settings, crear_en_arranque=False)


@pytest.fixture
def cliente_nuevo(app):
    """Fábrica de clientes sin sesión."""
    from fastapi.testclient import TestClient
    clientes = []

    def _crear():
        c = TestClient(app)
        clientes.append(c)
        return c
    yield _crear
    for c in clientes:
        c.close()


@pytest.fixture
def entrar(cliente_nuevo):
    """entrar(rol) -> (cliente con sesión, csrf_token)."""
    def _entrar(rol: str):
        c = cliente_nuevo()
        r = c.post("/api/auth/login", json={"username": USUARIOS[rol], "password": CLAVES[rol]})
        assert r.status_code == 200, r.text
        return c, r.json()["csrf_token"]
    return _entrar


@pytest.fixture
def sin_aviso(fabrica):
    """sin_aviso(rol): deja al usuario de ese rol sin aviso aceptado; al terminar lo restablece como aceptado."""
    from api.modelos import ahora
    tocados: list[str] = []

    def _poner(rol: str):
        with fabrica() as db:
            db.execute(text("UPDATE usuarios SET aviso_aceptado_en=NULL WHERE username=:u"), {"u": USUARIOS[rol]})
            db.commit()
        tocados.append(rol)
    yield _poner
    with fabrica() as db:
        for rol in tocados:
            db.execute(text("UPDATE usuarios SET aviso_aceptado_en=:t WHERE username=:u"),
                       {"t": ahora(), "u": USUARIOS[rol]})
        db.commit()
