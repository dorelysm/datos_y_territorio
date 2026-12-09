"""Parámetros del modelo (FR-036): pesos, umbrales de nivel y umbrales de lluvia, con historial."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from api import bitacora
from api.config import Settings
from api.db import get_db
from api.modelos import Parametro, ParametroHistorial, Usuario, Zona, ahora
from api import recalculo
from api.seguridad import get_settings_app, ip_cliente, requiere_rol

router = APIRouter(prefix="/api/admin/parametros", tags=["administración"])
solo_admin = requiere_rol("administrador")

# idea.md §4: w1 + w2 = 1 con piso w2 >= 0.3; niveles iniciales crítico >= 50, alto >= 35, medio >= 20.
DEFECTOS = {
    "pesos": {"w1": 0.7, "w2": 0.3},
    "umbrales_nivel": {"medio": 20.0, "alto": 35.0, "critico": 50.0},
}


class Pesos(BaseModel):
    w1: float = Field(ge=0, le=1)
    w2: float = Field(ge=0.3, le=1)

    @model_validator(mode="after")
    def _suma(self):
        if abs(self.w1 + self.w2 - 1) > 1e-6:
            raise ValueError("w1 + w2 debe ser 1.")
        return self


class UmbralesNivel(BaseModel):
    medio: float = Field(ge=0, le=100)
    alto: float = Field(ge=0, le=100)
    critico: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def _orden(self):
        if not (self.medio < self.alto < self.critico):
            raise ValueError("Los umbrales deben ser ascendentes: medio < alto < crítico.")
        return self


class ParametrosEntrada(BaseModel):
    pesos: Pesos | None = None
    umbrales_nivel: UmbralesNivel | None = None
    umbrales_lluvia: dict[str, float] | None = None

    @model_validator(mode="after")
    def _algo(self):
        if self.pesos is None and self.umbrales_nivel is None and not self.umbrales_lluvia:
            raise ValueError("Envía al menos un parámetro.")
        for zona, mm in (self.umbrales_lluvia or {}).items():
            if mm <= 0:
                raise ValueError(f"El umbral de lluvia de la zona {zona} debe ser mayor que 0.")
        return self


CLAVES = ("pesos", "umbrales_nivel", "umbrales_lluvia")


def asegurar_parametros(db: Session) -> dict[str, dict]:
    """Siembra los valores por defecto que falten y devuelve los parámetros vigentes.

    Las siembras usan ON CONFLICT DO NOTHING: dos peticiones simultáneas no chocan."""
    de_zonas = {z: float(u) for z, u in db.execute(
        select(Zona.id_zona, Zona.umbral_lluvia_mm_h).where(Zona.umbral_lluvia_mm_h.is_not(None))
        .distinct()).all()}
    for clave, valor in {**DEFECTOS, "umbrales_lluvia": de_zonas}.items():
        db.execute(pg_insert(Parametro).values(clave=clave, valor=valor).on_conflict_do_nothing())
    actuales = {p.clave: p for p in db.scalars(select(Parametro).where(Parametro.clave.in_(CLAVES))).all()}
    lluvia = dict(actuales["umbrales_lluvia"].valor or {})
    nuevos = {z: u for z, u in de_zonas.items() if z not in lluvia}
    if nuevos:  # zonas cargadas después de la siembra inicial
        actuales["umbrales_lluvia"].valor = {**lluvia, **nuevos}
    db.commit()
    return {k: actuales[k].valor for k in CLAVES}


@router.get("", summary="Ver los parámetros del modelo",
            description="Rol requerido: administrador. Pesos w1 y w2, umbrales de nivel y umbrales de "
            "lluvia por zona; siembra los valores por defecto si faltan.")
def ver(db: Session = Depends(get_db), _: Usuario = Depends(solo_admin)):
    return asegurar_parametros(db)


@router.put("", summary="Cambiar los parámetros del modelo",
            description="Rol requerido: administrador. Exige X-CSRF-Token. Valida w2 >= 0,3 y w1 + w2 = 1, "
            "umbrales de nivel ascendentes entre 0 y 100 y umbrales de lluvia > 0 de zonas existentes. "
            "Cada cambio guarda fecha, usuario, valor anterior y nuevo, y dispara el recálculo (sin efecto hasta F1).")
def cambiar(datos: ParametrosEntrada, request: Request, db: Session = Depends(get_db),
            admin: Usuario = Depends(solo_admin), settings: Settings = Depends(get_settings_app)):
    vigentes = asegurar_parametros(db)
    nuevos: dict[str, dict] = {}
    if datos.pesos:
        nuevos["pesos"] = datos.pesos.model_dump()
    if datos.umbrales_nivel:
        nuevos["umbrales_nivel"] = datos.umbrales_nivel.model_dump()
    if datos.umbrales_lluvia:
        desconocidas = sorted(set(datos.umbrales_lluvia) - set(vigentes["umbrales_lluvia"]))
        if desconocidas:
            raise HTTPException(status_code=422, detail="Zonas desconocidas: " + ", ".join(desconocidas))
        nuevos["umbrales_lluvia"] = {**vigentes["umbrales_lluvia"], **datos.umbrales_lluvia}
    cambiadas = []
    for clave, valor in nuevos.items():
        if valor == vigentes[clave]:
            continue
        db.add(ParametroHistorial(clave=clave, valor_anterior=vigentes[clave], valor_nuevo=valor,
                                  usuario_id=admin.id))
        fila = db.get(Parametro, clave)
        fila.valor, fila.actualizado_en, fila.usuario_id = valor, ahora(), admin.id
        cambiadas.append(clave)
    if cambiadas:
        bitacora.registrar(db, "parametros_modificar", usuario_id=admin.id, objeto=", ".join(cambiadas),
                           ip=ip_cliente(request, settings))
    db.commit()  # cambio, historial y bitácora se confirman juntos
    if cambiadas:
        recalculo.ejecutar("parametros: " + ", ".join(cambiadas))
    return asegurar_parametros(db)
