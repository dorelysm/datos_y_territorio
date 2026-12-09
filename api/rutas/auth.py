"""Autenticación: login, logout, sesión actual y aceptación del aviso de privacidad."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.config import Settings
from api.db import get_db
from api.esquemas import LoginEntrada, Mensaje, SesionSalida, UsuarioSalida
from api.modelos import IntentoLogin, Sesion, Usuario, ahora
from api.seguridad import (
    COOKIE_SESION, crear_sesion, get_settings_app, ip_cliente, revocar_sesion, sesion_actual, verificar_clave,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

MENSAJE_LOGIN = "Usuario o clave incorrectos."
MAX_INTENTOS = 5  # por usuario e IP en 15 minutos
MAX_INTENTOS_USUARIO = 20  # por usuario, desde cualquier IP, en 15 minutos
VENTANA_INTENTOS = timedelta(minutes=15)
MENSAJE_BLOQUEO = "Demasiados intentos fallidos. Espera 15 minutos antes de volver a intentarlo."


def _salida(sesion: Sesion, usuario: Usuario) -> SesionSalida:
    return SesionSalida(usuario=UsuarioSalida.model_validate(usuario),
                        csrf_token=sesion.csrf_token, expira_en=sesion.expira_en)


@router.post("/login", response_model=SesionSalida,
             summary="Iniciar sesión", description="Rol requerido: ninguno (público). "
             "Tras 5 intentos fallidos por usuario e IP (o 20 por usuario desde cualquier IP) en 15 minutos responde 429 con Retry-After. Pone la cookie de sesión HttpOnly y devuelve el token CSRF para la cabecera X-CSRF-Token.")
def login(datos: LoginEntrada, request: Request, response: Response, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings_app)):
    ip = ip_cliente(request, settings)
    nombre = datos.username.strip().lower()  # el nombre de usuario no distingue mayúsculas
    desde = ahora() - VENTANA_INTENTOS
    por_ip = (IntentoLogin.username == nombre, IntentoLogin.ip == ip, IntentoLogin.fecha > desde)
    por_usuario = (IntentoLogin.username == nombre, IntentoLogin.fecha > desde)  # sin importar la IP
    for filtro, maximo in ((por_ip, MAX_INTENTOS), (por_usuario, MAX_INTENTOS_USUARIO)):
        if (db.scalar(select(func.count()).select_from(IntentoLogin).where(*filtro)) or 0) >= maximo:
            primero = db.scalar(select(func.min(IntentoLogin.fecha)).where(*filtro))
            espera = max(1, int((primero + VENTANA_INTENTOS - ahora()).total_seconds())) if primero else 900
            raise HTTPException(status_code=429, detail=MENSAJE_BLOQUEO, headers={"Retry-After": str(espera)})
    usuario = db.scalar(select(Usuario).where(func.lower(Usuario.username) == nombre))
    # Se verifica siempre (con hash falso si no existe) para no revelar si el usuario existe.
    valida = verificar_clave(datos.password, usuario.password_hash if usuario else None)
    if not (valida and usuario and usuario.activo):
        db.execute(delete(IntentoLogin).where(IntentoLogin.fecha < desde))
        db.add(IntentoLogin(username=nombre[:60], ip=ip))
        db.commit()
        raise HTTPException(status_code=401, detail=MENSAJE_LOGIN)
    db.execute(delete(IntentoLogin).where(IntentoLogin.username == nombre, IntentoLogin.ip == ip))
    token, sesion = crear_sesion(db, usuario, settings)
    response.set_cookie(COOKIE_SESION, token, httponly=True, samesite="lax", secure=settings.es_prod,
                        max_age=settings.SESSION_HOURS * 3600, path="/")
    return _salida(sesion, usuario)


@router.post("/logout", response_model=Mensaje, summary="Cerrar sesión",
             description="Rol requerido: cualquier usuario con sesión. Exige X-CSRF-Token.")
def logout(response: Response, db: Session = Depends(get_db),
           par: tuple[Sesion, Usuario] = Depends(sesion_actual)):
    revocar_sesion(db, par[0])
    response.delete_cookie(COOKIE_SESION, path="/")
    return Mensaje(detalle="Sesión cerrada.")


@router.get("/yo", response_model=SesionSalida, summary="Usuario de la sesión actual",
            description="Rol requerido: cualquier usuario con sesión.")
def yo(par: tuple[Sesion, Usuario] = Depends(sesion_actual)):
    return _salida(*par)


@router.post("/aceptar-aviso", response_model=UsuarioSalida, summary="Aceptar el aviso de privacidad",
             description="Rol requerido: cualquier usuario con sesión. Exige X-CSRF-Token (NFR-016).")
def aceptar_aviso(db: Session = Depends(get_db), par: tuple[Sesion, Usuario] = Depends(sesion_actual)):
    usuario = par[1]
    usuario.aviso_aceptado_en = ahora()
    db.commit()
    return UsuarioSalida.model_validate(usuario)
