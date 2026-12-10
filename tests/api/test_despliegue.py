"""Pruebas del despliegue en Railway: salud, HSTS en producción y control de la clave de desarrollo."""
from __future__ import annotations

import secrets

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from api.config import ConfigError, Settings
from api.main import create_app

URL_SIN_BASE = "postgresql+psycopg://usuario:clave@127.0.0.1:1/nada"  # puerto 1: nadie escucha


def _settings_prod(**cambios) -> Settings:
    valores = dict(ENTORNO="prod", DATABASE_URL=URL_SIN_BASE, SECRET_KEY=secrets.token_urlsafe(48),
                   DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(), ADMIN_PASSWORD="clave-larga-de-prueba")
    valores.update(cambios)
    return Settings(_env_file=None, **valores)


def test_salud_ok_con_base(cliente_nuevo):
    r = cliente_nuevo().get("/api/salud")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok"}


def test_salud_503_sin_base_y_sin_detalles():
    with TestClient(create_app(_settings_prod(), crear_en_arranque=False)) as cliente:
        r = cliente.get("/api/salud")
    assert r.status_code == 503
    assert r.json() == {"estado": "sin base de datos"}  # no expone el error ni la URL


def test_hsts_solo_en_produccion(cliente_nuevo):
    with TestClient(create_app(_settings_prod(), crear_en_arranque=False)) as cliente:
        assert cliente.get("/api/salud").headers.get("Strict-Transport-Security") == "max-age=31536000"
    assert "Strict-Transport-Security" not in cliente_nuevo().get("/api/salud").headers


@pytest.mark.parametrize("url", [
    "postgresql://territorio:territorio_dev@h:5432/x",
    "postgresql://territorio:territorio%5Fdev@h:5432/x",  # misma clave, codificada
])
def test_produccion_rechaza_clave_de_desarrollo(url):
    with pytest.raises((ConfigError, ValueError)):
        _settings_prod(DATABASE_URL=url)


@pytest.mark.parametrize("ruta", ["/docs", "/redoc", "/openapi.json"])
def test_documentacion_oculta_en_produccion(ruta, cliente_nuevo):
    with TestClient(create_app(_settings_prod(), crear_en_arranque=False)) as cliente:
        assert cliente.get(ruta).status_code == 404
    assert cliente_nuevo().get(ruta).status_code == 200  # en desarrollo sigue disponible
