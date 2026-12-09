"""Autenticación: login, logout, sesión actual y aceptación del aviso de privacidad."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from api.config import Settings
from api.db import get_db
from api.esquemas import LoginEntrada, Mensaje, SesionSalida, UsuarioSalida
from api.modelos import Sesion, Usuario, ahora
from api.seguridad import (
    COOKIE_SESION, crear_sesion, get_settings_app, revocar_sesion, sesion_actual, verificar_clave,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

MENSAJE_LOGIN = "Usuario o clave incorrectos."


def _salida(sesion: Sesion, usuario: Usuario) -> SesionSalida:
    return SesionSalida(usuario=UsuarioSalida.model_validate(usuario),
                        csrf_token=sesion.csrf_token, expira_en=sesion.expira_en)


@router.post("/login", response_model=SesionSalida,
             summary="Iniciar sesión", description="Rol requerido: ninguno (público). "
             "Pone la cookie de sesión HttpOnly y devuelve el token CSRF para la cabecera X-CSRF-Token.")
def login(datos: LoginEntrada, response: Response, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings_app)):
    usuario = db.scalar(select(Usuario).where(Usuario.username == datos.username))
    # Se verifica siempre (con hash falso si no existe) para no revelar si el usuario existe.
    valida = verificar_clave(datos.password, usuario.password_hash if usuario else None)
    if not (valida and usuario and usuario.activo):
        raise HTTPException(status_code=401, detail=MENSAJE_LOGIN)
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
