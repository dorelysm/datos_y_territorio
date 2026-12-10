"""Contraseñas (Argon2), cifrado (Fernet), sesiones, CSRF y roles."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import ConfigError, Settings
from api.db import get_db
from api.modelos import Sesion, Usuario, ahora

COOKIE_SESION = "sesion"
CABECERA_CSRF = "X-CSRF-Token"
METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}

_hasher = PasswordHasher()
_HASH_FALSO = _hasher.hash("clave-inexistente-para-igualar-tiempos")


# ---- Contraseñas -----------------------------------------------------------------------

def hashear_clave(clave: str) -> str:
    return _hasher.hash(clave)


def verificar_clave(clave: str, hash_guardado: str | None) -> bool:
    """Verifica en tiempo similar exista o no el usuario (hash_guardado=None)."""
    try:
        return _hasher.verify(hash_guardado or _HASH_FALSO, clave) and hash_guardado is not None
    except (VerificationError, InvalidHashError):
        return False


# ---- Cifrado de columnas ---------------------------------------------------------------

def crear_fernet(settings: Settings) -> Fernet:
    if not settings.DATA_ENCRYPTION_KEY:
        raise ConfigError("Falta DATA_ENCRYPTION_KEY (genera una con Fernet.generate_key()).")
    try:
        return Fernet(settings.DATA_ENCRYPTION_KEY.encode())
    except ValueError as exc:
        raise ConfigError("DATA_ENCRYPTION_KEY no es una clave Fernet válida.") from exc


def cifrar(fernet: Fernet, valor: object) -> bytes | None:
    if valor is None:
        return None
    return fernet.encrypt(str(valor).encode("utf-8"))


def descifrar(fernet: Fernet, dato: bytes | None) -> str | None:
    if dato is None:
        return None
    try:
        return fernet.decrypt(bytes(dato)).decode("utf-8")
    except InvalidToken as exc:
        raise ConfigError("No se pudo descifrar: DATA_ENCRYPTION_KEY no corresponde a los datos.") from exc


# ---- Sesiones --------------------------------------------------------------------------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def crear_sesion(db: Session, usuario: Usuario, settings: Settings) -> tuple[str, Sesion]:
    """Devuelve (token en claro para la cookie, fila de sesión). En la base solo queda el hash."""
    token = secrets.token_urlsafe(32)
    sesion = Sesion(
        token_hash=_hash_token(token),
        csrf_token=secrets.token_urlsafe(24),
        usuario_id=usuario.id,
        expira_en=ahora() + timedelta(hours=settings.SESSION_HOURS),
    )
    db.add(sesion)
    db.commit()
    return token, sesion


def validar_sesion(db: Session, token: str | None) -> tuple[Sesion, Usuario] | None:
    if not token:
        return None
    sesion = db.scalar(select(Sesion).where(Sesion.token_hash == _hash_token(token)))
    if sesion is None or sesion.revocada or sesion.expira_en <= ahora():
        return None
    usuario = db.get(Usuario, sesion.usuario_id)
    if usuario is None or not usuario.activo:
        return None
    return sesion, usuario


def revocar_sesion(db: Session, sesion: Sesion) -> None:
    sesion.revocada = True
    db.commit()


# ---- Dependencias de FastAPI -----------------------------------------------------------

def get_settings_app(request: Request) -> Settings:
    return request.app.state.settings


def sesion_actual(request: Request, db: Session = Depends(get_db)) -> tuple[Sesion, Usuario]:
    """Exige sesión válida; en POST/PUT/PATCH/DELETE exige además la cabecera X-CSRF-Token."""
    par = validar_sesion(db, request.cookies.get(COOKIE_SESION))
    if par is None:
        raise HTTPException(status_code=401, detail="Sesión no válida o vencida.")
    sesion, _ = par
    if request.method not in METODOS_SEGUROS:
        enviado = request.headers.get(CABECERA_CSRF, "")
        if not hmac.compare_digest(enviado, sesion.csrf_token):
            raise HTTPException(status_code=403, detail="Token CSRF ausente o incorrecto.")
    return par


def usuario_actual(par: tuple[Sesion, Usuario] = Depends(sesion_actual)) -> Usuario:
    """Usuario de la sesión; exige el aviso de privacidad aceptado (NFR-016)."""
    usuario = par[1]
    if usuario.aviso_aceptado_en is None:
        raise HTTPException(
            status_code=403,
            detail="Debes aceptar el aviso de privacidad antes de usar el sistema.",
            headers={"X-Aviso-Pendiente": "1"},
        )
    return usuario


def requiere_rol(*roles: str):
    """Dependencia: 401 sin sesión, 403 sin aviso aceptado o si el rol no está permitido."""

    def dependencia(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol not in roles:
            raise HTTPException(status_code=403, detail="Tu rol no tiene acceso a este recurso.")
        return usuario

    return dependencia


def ip_cliente(request: Request, settings: Settings) -> str:
    """IP de origen. Detrás de un proxy de confianza (TRUST_PROXY=true) se usa X-Real-IP si viene; si no,
    el salto de X-Forwarded-For que añadió ese proxy: el n-ésimo desde la derecha (TRUSTED_PROXY_HOPS).
    Los saltos más a la izquierda los puede escribir el cliente y nunca se usan."""
    if settings.TRUST_PROXY:
        real = request.headers.get("x-real-ip", "").strip()
        if real:
            return real[:64]
        saltos = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(saltos) >= settings.TRUSTED_PROXY_HOPS:
            return saltos[-settings.TRUSTED_PROXY_HOPS][:64]
    return (request.client.host if request.client else "desconocida")[:64]


def get_fernet(settings: Settings = Depends(get_settings_app)) -> Fernet:
    """Dependencia: cifrador de columnas sensibles (falla con ConfigError si falta la clave)."""
    return crear_fernet(settings)


def huella(settings: Settings, texto: str) -> str:
    """HMAC-SHA256 (SECRET_KEY) de un texto: permite correlacionar consultas sin guardarlas en claro."""
    return hmac.new(settings.SECRET_KEY.encode(), texto.encode(), hashlib.sha256).hexdigest()
