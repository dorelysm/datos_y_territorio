"""Esquemas Pydantic de entrada y salida."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginEntrada(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=256)


class UsuarioSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    rol: str
    aviso_aceptado_en: datetime | None = None


class SesionSalida(BaseModel):
    usuario: UsuarioSalida
    csrf_token: str
    expira_en: datetime


class InmuebleBasico(BaseModel):
    """Atributos físicos (visibles para analista y administrador)."""
    model_config = ConfigDict(from_attributes=True)
    id_inmueble: str
    codigo_predial: str | None = None
    direccion_aprox: str | None = None
    barrio: str | None = None
    localidad: str | None = None
    id_zona: str | None = None
    tipo_amenaza: str | None = None
    fuente_amenaza: str | None = None
    nivel_amenaza: str | None = None
    distancia_cauce_m: float | None = None
    distancia_vegetacion_m: float | None = None
    pendiente_terreno_pct: float | None = None
    uso: str | None = None
    estrato: int | None = None
    tipo_ocupacion: str | None = None
    material_predominante: str | None = None
    num_pisos: int | None = None
    anio_construccion_aprox: int | None = None
    estado_estructural: str | None = None
    area_construida_m2: float | None = None
    tiene_alcantarillado: bool | None = None
    tiene_muro_contencion: bool | None = None
    eventos_previos: int | None = None
    fecha_ultimo_evento: date | None = None
    avaluo_catastral_cop: int | None = None
    fecha_ultima_visita: date | None = None
    latitud: float | None = None
    longitud: float | None = None
    dato_imputado: bool | None = None
    campos_imputados: str | None = None
    construccion_nueva: bool | None = None
    sin_visita: bool | None = None
    visita_tecnica_prioritaria: bool | None = None
    # Riesgo y plan (solo si el modelo y el plan están vigentes; si no, None). Sin datos de hogares.
    puntaje: float | None = None
    nivel_riesgo: str | None = None
    posicion: int | None = None
    medida: str | None = None
    regla_id: str | None = None


class PoblacionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    num_hogares: int | None = None
    num_personas: int | None = None
    menores_5: int | None = None
    adultos_mayores: int | None = None
    personas_discapacidad: int | None = None


class InmuebleDetalle(InmuebleBasico):
    poblacion: PoblacionSalida | None = None
    # Componentes del riesgo en escala 0 a 100, las 3 variables que más pesan y el efecto del plan.
    amenaza: int | None = None
    vuln_fisica: int | None = None
    vuln_social: int | None = None
    exposicion: int | None = None
    top_variables: list[str] = []
    regla_texto: str | None = None
    nivel_despues: str | None = None
    puntaje_despues: float | None = None


class FiltrosInmuebles(BaseModel):
    """Valores disponibles para los filtros de la lista priorizada."""
    localidades: list[str]
    barrios: list[str]
    zonas: list[str]
    tipos_amenaza: list[str]
    niveles_riesgo: list[str]


class PaginaInmuebles(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[InmuebleBasico]


class ZonaSalida(BaseModel):
    id_zona: str
    nombre_zona: str | None = None
    tipo_amenaza: str | None = None
    fuente: str | None = None
    localidad: str | None = None
    barrios: str | None = None
    umbral_lluvia_mm_h: float | None = None
    nivel_amenaza: str | None = None
    num_inmuebles: int = 0


class ResultadoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id_inmueble: str
    puntaje: float | None = None
    nivel: str | None = None
    posicion: int | None = None
    amenaza: float | None = None
    vuln_fisica: float | None = None
    vuln_social: float | None = None
    exposicion: float | None = None
    top_variables: str | None = None


class PasoPlan(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    orden: int
    id_zona: str | None = None
    medida: str | None = None
    regla: str | None = None
    inmuebles: int | None = None
    personas: int | None = None
    personas_vulnerables: int | None = None
    criticos_antes: int | None = None
    criticos_despues: int | None = None
    costo_estimado: int | None = None


class Mensaje(BaseModel):
    detalle: str
