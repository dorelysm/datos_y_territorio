"""Configuración desde variables de entorno (pydantic-settings).

En ENTORNO=prod la API se niega a arrancar con secretos ausentes o débiles.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from cryptography.fernet import Fernet
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[1]

DATABASE_URL_DEV = "postgresql+psycopg://territorio:territorio_dev@localhost:5435/territorio_previene"


class ConfigError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=RAIZ / ".env", extra="ignore")

    ENTORNO: str = "dev"
    DATABASE_URL: str = DATABASE_URL_DEV
    # Clave HMAC para pseudonimizar datos en la bitácora (consultas por dirección); no firma sesiones.
    SECRET_KEY: str = ""
    DATA_ENCRYPTION_KEY: str = ""
    SESSION_HOURS: int = 8
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""
    MIN_PUBLIC_COUNT: int = 5
    ADDRESS_SEARCH_LIMIT_PER_HOUR: int = 20
    TRUST_PROXY: bool = False
    # Saltos de proxy de confianza: se usa el X-Forwarded-For del salto n-ésimo desde la derecha.
    TRUSTED_PROXY_HOPS: int = 1
    CORS_ORIGINS: str = ""
    # Token de servicio del nodo central de campo (texto en claro; la API compara su SHA-256). Vacío = ingesta apagada.
    CAMPO_INGEST_TOKEN: str = ""
    # Carpeta con index.html y assets/ (interfaz web). Vacío = dist/ (salida de `npm run build`) si existe;
    # si no, la raíz del repositorio.
    FRONTEND_DIR: str = ""
    # Asistente Atlas: servidor QVAC de la organización (API compatible con OpenAI). Ninguna es obligatoria
    # para arrancar: sin QVAC_BASE_URL y QVAC_API_KEY el asistente responde 503 y el resto de la API sigue igual.
    QVAC_BASE_URL: str = ""
    QVAC_API_KEY: SecretStr = SecretStr("")
    QVAC_MODEL: str = "qwen4-mtp"
    # Ruta a un certificado de CA propio (opcional). Nunca se desactiva la verificación TLS.
    QVAC_CA_BUNDLE: str = ""
    QVAC_TIMEOUT_SECONDS: float = 60
    # Límites de preguntas a Atlas por usuario.
    ATLAS_LIMIT_PER_MINUTE: int = 10
    ATLAS_LIMIT_PER_HOUR: int = 60
    # Costo acotado por pregunta: plazo total y preguntas simultáneas por proceso.
    ATLAS_DEADLINE_SECONDS: float = 45
    ATLAS_MAX_CONCURRENT: int = 4

    @property
    def carpeta_frontend(self) -> Path:
        if self.FRONTEND_DIR:
            return Path(self.FRONTEND_DIR).resolve()
        compilada = RAIZ / "dist"
        return compilada if (compilada / "index.html").is_file() else RAIZ

    @property
    def qvac_configurado(self) -> bool:
        return bool(self.QVAC_BASE_URL.strip() and self.QVAC_API_KEY.get_secret_value().strip())

    @property
    def es_prod(self) -> bool:
        return self.ENTORNO.lower() == "prod"

    @property
    def url_sqlalchemy(self) -> str:
        """Normaliza postgresql:// a postgresql+psycopg:// (driver psycopg 3)."""
        url = self.DATABASE_URL
        for prefijo in ("postgresql://", "postgres://"):
            if url.startswith(prefijo):
                return "postgresql+psycopg://" + url[len(prefijo):]
        return url

    @property
    def origenes_cors(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @model_validator(mode="after")
    def _validar(self) -> "Settings":
        if self.ENTORNO.lower() not in ("dev", "prod"):
            raise ValueError("ENTORNO debe ser 'dev' o 'prod'")
        if self.SESSION_HOURS < 1:
            raise ValueError("SESSION_HOURS debe ser al menos 1")
        if self.TRUSTED_PROXY_HOPS < 1:
            raise ValueError("TRUSTED_PROXY_HOPS debe ser al menos 1")
        if self.DATA_ENCRYPTION_KEY:
            try:
                Fernet(self.DATA_ENCRYPTION_KEY.encode())
            except (ValueError, TypeError) as exc:
                raise ValueError("DATA_ENCRYPTION_KEY no es una clave Fernet válida.") from exc
        if self.es_prod:
            problemas = []
            if len(self.SECRET_KEY) < 32:
                problemas.append("SECRET_KEY (mínimo 32 caracteres)")
            if not self.DATA_ENCRYPTION_KEY:
                problemas.append("DATA_ENCRYPTION_KEY")
            if len(self.ADMIN_PASSWORD) < 12:
                problemas.append("ADMIN_PASSWORD (mínimo 12 caracteres)")
            if "territorio_dev" in unquote(self.DATABASE_URL):  # también si viene codificada (%5F)
                problemas.append("DATABASE_URL (clave de desarrollo)")
            if any(h in o.lower() for o in self.origenes_cors for h in ("localhost", "127.0.0.1")):
                problemas.append("CORS_ORIGINS (no puede incluir localhost)")
            if self.QVAC_BASE_URL.strip() and not self.QVAC_BASE_URL.strip().lower().startswith("https://"):
                problemas.append("QVAC_BASE_URL (debe usar https)")
            if self.CAMPO_INGEST_TOKEN and len(self.CAMPO_INGEST_TOKEN) < 32:
                problemas.append("CAMPO_INGEST_TOKEN (mínimo 32 caracteres)")
            if problemas:
                raise ConfigError("Configuración insegura en producción: " + ", ".join(problemas))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
