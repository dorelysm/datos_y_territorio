"""Tablas (SQLAlchemy 2 + GeoAlchemy2). Esquema estable para los bloques A, B y C."""
from __future__ import annotations

from datetime import date, datetime, timezone

from geoalchemy2 import Geometry
from sqlalchemy import func
from sqlalchemy import (
    JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary,
    String, Text, UniqueConstraint,
)
from sqlalchemy import Uuid
from sqlalchemy.orm import Mapped, mapped_column

from api.db import Base

ROLES = ("administrador", "analista", "tecnico", "ciudadano")


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _fecha() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=ahora)


class Zona(Base):
    """Un polígono por zona y nivel de amenaza (cada id_zona aparece con nivel media y alta)."""
    __tablename__ = "zonas"
    __table_args__ = (UniqueConstraint("id_zona", "nivel_amenaza"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_zona: Mapped[str] = mapped_column(String(20), index=True)
    nombre_zona: Mapped[str | None] = mapped_column(String(200))
    tipo_amenaza: Mapped[str | None] = mapped_column(String(40))
    fuente: Mapped[str | None] = mapped_column(String(200))
    localidad: Mapped[str | None] = mapped_column(String(100))
    barrios: Mapped[str | None] = mapped_column(Text)
    umbral_lluvia_mm_h: Mapped[float | None] = mapped_column(Float)
    nivel_amenaza: Mapped[str | None] = mapped_column(String(20))
    geom = mapped_column(Geometry("GEOMETRY", srid=4326, spatial_index=True))


class Cauce(Base):
    __tablename__ = "cauces"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_zona: Mapped[str | None] = mapped_column(String(20))
    nombre_zona: Mapped[str | None] = mapped_column(String(200))
    tipo_amenaza: Mapped[str | None] = mapped_column(String(40))
    fuente: Mapped[str | None] = mapped_column(String(200))
    geom = mapped_column(Geometry("GEOMETRY", srid=4326, spatial_index=True))


class Inmueble(Base):
    """Solo atributos físicos. La composición de población va en PoblacionInmueble."""
    __tablename__ = "inmuebles"
    id_inmueble: Mapped[str] = mapped_column(String(20), primary_key=True)
    codigo_predial: Mapped[str | None] = mapped_column(String(40))
    direccion_aprox: Mapped[str | None] = mapped_column(String(200), index=True)
    barrio: Mapped[str | None] = mapped_column(String(100), index=True)
    localidad: Mapped[str | None] = mapped_column(String(100))
    id_zona: Mapped[str | None] = mapped_column(String(20), index=True)
    tipo_amenaza: Mapped[str | None] = mapped_column(String(40))
    fuente_amenaza: Mapped[str | None] = mapped_column(String(200))
    nivel_amenaza: Mapped[str | None] = mapped_column(String(20))
    distancia_cauce_m: Mapped[float | None] = mapped_column(Float)
    distancia_vegetacion_m: Mapped[float | None] = mapped_column(Float)
    pendiente_terreno_pct: Mapped[float | None] = mapped_column(Float)
    uso: Mapped[str | None] = mapped_column(String(40))
    estrato: Mapped[int | None] = mapped_column(Integer)
    tipo_ocupacion: Mapped[str | None] = mapped_column(String(40))
    material_predominante: Mapped[str | None] = mapped_column(String(60))
    num_pisos: Mapped[int | None] = mapped_column(Integer)
    anio_construccion_aprox: Mapped[int | None] = mapped_column(Integer)
    estado_estructural: Mapped[str | None] = mapped_column(String(20))
    area_construida_m2: Mapped[float | None] = mapped_column(Float)
    tiene_alcantarillado: Mapped[bool | None] = mapped_column(Boolean)
    tiene_muro_contencion: Mapped[bool | None] = mapped_column(Boolean)
    eventos_previos: Mapped[int | None] = mapped_column(Integer)
    fecha_ultimo_evento: Mapped[date | None] = mapped_column(Date)
    avaluo_catastral_cop: Mapped[int | None] = mapped_column(BigInteger)
    fecha_ultima_visita: Mapped[date | None] = mapped_column(Date)
    id_conflicto: Mapped[bool | None] = mapped_column(Boolean)
    coordenadas_corregidas: Mapped[bool | None] = mapped_column(Boolean)
    barrio_no_reconocido: Mapped[bool | None] = mapped_column(Boolean)
    dato_imputado: Mapped[bool | None] = mapped_column(Boolean)
    campos_imputados: Mapped[str | None] = mapped_column(Text)
    construccion_nueva: Mapped[bool | None] = mapped_column(Boolean)
    sin_visita: Mapped[bool | None] = mapped_column(Boolean)
    visita_tecnica_prioritaria: Mapped[bool | None] = mapped_column(Boolean)
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))


class PoblacionInmueble(Base):
    """Totales por inmueble (el modelo los necesita). Solo analista y administrador."""
    __tablename__ = "poblacion_inmueble"
    id_inmueble: Mapped[str] = mapped_column(ForeignKey("inmuebles.id_inmueble"), primary_key=True)
    num_hogares: Mapped[int | None] = mapped_column(Integer)
    num_personas: Mapped[int | None] = mapped_column(Integer)
    # Composición vulnerable: cifrada con Fernet (como hogares). num_personas queda en claro
    # porque alimenta los agregados públicos y la exposición.
    menores_5_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    adultos_mayores_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    personas_discapacidad_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)


COLUMNAS_POBLACION_CIFRADAS = ("menores_5", "adultos_mayores", "personas_discapacidad")


class Hogar(Base):
    """Datos sensibles de hogares (DR-003). Las columnas *_cifrado llevan Fernet."""
    __tablename__ = "hogares"
    id_hogar: Mapped[str] = mapped_column(String(20), primary_key=True)
    id_inmueble: Mapped[str] = mapped_column(ForeignKey("inmuebles.id_inmueble"), index=True)
    acepta_notificaciones: Mapped[bool | None] = mapped_column(Boolean)
    num_personas_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    menores_5_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    adultos_mayores_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    personas_discapacidad_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    jefe_hogar_sexo_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    jefe_hogar_rango_edad_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    grupo_sisben_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    tenencia_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    canal_contacto_preferido_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    telefono_enmascarado_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)


COLUMNAS_HOGAR_CIFRADAS = (
    "num_personas", "menores_5", "adultos_mayores", "personas_discapacidad", "jefe_hogar_sexo",
    "jefe_hogar_rango_edad", "grupo_sisben", "tenencia", "canal_contacto_preferido",
    "telefono_enmascarado",
)


class Evento(Base):
    __tablename__ = "eventos"
    id_evento: Mapped[str] = mapped_column(String(20), primary_key=True)
    fecha: Mapped[date | None] = mapped_column(Date)
    tipo_evento: Mapped[str | None] = mapped_column(String(40))
    id_zona: Mapped[str | None] = mapped_column(String(20), index=True)
    barrio: Mapped[str | None] = mapped_column(String(100))
    lluvia_mm_24h: Mapped[float | None] = mapped_column(Float)
    viviendas_afectadas: Mapped[int | None] = mapped_column(Integer)
    viviendas_destruidas: Mapped[int | None] = mapped_column(Integer)
    personas_afectadas: Mapped[int | None] = mapped_column(Integer)
    personas_heridas: Mapped[int | None] = mapped_column(Integer)
    atendido_por: Mapped[str | None] = mapped_column(String(100))
    fecha_futura: Mapped[bool | None] = mapped_column(Boolean)
    barrio_no_reconocido: Mapped[bool | None] = mapped_column(Boolean)
    geom = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))


class EstacionZona(Base):
    __tablename__ = "estaciones_zonas"
    id_estacion: Mapped[str] = mapped_column(String(20), primary_key=True)
    id_zona: Mapped[str] = mapped_column(String(20), primary_key=True)
    nombre: Mapped[str | None] = mapped_column(String(100))


class LluviaHoraria(Base):
    __tablename__ = "lluvia_horaria"
    id_estacion: Mapped[str] = mapped_column(String(20), primary_key=True)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    lluvia_mm: Mapped[float | None] = mapped_column(Float)


class Costo(Base):
    __tablename__ = "costos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    medida: Mapped[str] = mapped_column(String(60))
    costo_unitario_cop: Mapped[int | None] = mapped_column(BigInteger)
    unidad: Mapped[str | None] = mapped_column(String(40))


class ResultadoRiesgo(Base):
    """Columnas de DR-001 (se llena cuando exista resultados_riesgo.csv)."""
    __tablename__ = "resultados_riesgo"
    id_inmueble: Mapped[str] = mapped_column(ForeignKey("inmuebles.id_inmueble"), primary_key=True)
    puntaje: Mapped[float | None] = mapped_column(Float)
    nivel: Mapped[str | None] = mapped_column(String(20))
    posicion: Mapped[int | None] = mapped_column(Integer, index=True)
    amenaza: Mapped[float | None] = mapped_column(Float)
    vuln_fisica: Mapped[float | None] = mapped_column(Float)
    vuln_social: Mapped[float | None] = mapped_column(Float)
    exposicion: Mapped[float | None] = mapped_column(Float)
    top_variables: Mapped[str | None] = mapped_column(Text)


class PlanPrevencion(Base):
    """Columnas de DR-002 (se llena cuando exista plan_prevencion.csv)."""
    __tablename__ = "plan_prevencion"
    orden: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_zona: Mapped[str | None] = mapped_column(String(20))
    medida: Mapped[str | None] = mapped_column(String(60))
    regla: Mapped[str | None] = mapped_column(Text)
    inmuebles: Mapped[int | None] = mapped_column(Integer)
    personas: Mapped[int | None] = mapped_column(Integer)
    personas_vulnerables: Mapped[int | None] = mapped_column(Integer)
    criticos_antes: Mapped[int | None] = mapped_column(Integer)
    criticos_despues: Mapped[int | None] = mapped_column(Integer)
    costo_estimado: Mapped[int | None] = mapped_column(BigInteger)


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[str] = mapped_column(String(255))
    rol: Mapped[str] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    aviso_aceptado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = _fecha()
    __table_args__ = (Index("ux_usuarios_username_lower", func.lower(username), unique=True),)


class Sesion(Base):
    __tablename__ = "sesiones"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    creada_en: Mapped[datetime] = _fecha()
    expira_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revocada: Mapped[bool] = mapped_column(Boolean, default=False)


class Bitacora(Base):
    """Registro de accesos sensibles; retención de 12 meses (DR-005)."""
    __tablename__ = "bitacora"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, index=True)
    usuario_id: Mapped[int | None] = mapped_column(Integer)
    accion: Mapped[str] = mapped_column(String(60))
    objeto: Mapped[str | None] = mapped_column(String(200))
    ip: Mapped[str | None] = mapped_column(String(64))
    detalle: Mapped[str | None] = mapped_column(Text)


class ConsultaDireccion(Base):
    __tablename__ = "consultas_direccion"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ip: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    __table_args__ = (Index("ix_consultas_ip_fecha", "ip", "fecha"),)


class PerfilCiudadano(Base):
    """Preferencias de una persona natural con cuenta de rol ciudadano."""
    __tablename__ = "perfiles_ciudadano"
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), primary_key=True)
    barrio: Mapped[str | None] = mapped_column(String(100))
    acepta_notificaciones: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = _fecha()


class NotificacionCiudadana(Base):
    """Alerta simulada: solo se muestra dentro de la aplicación, nunca se envía por otro canal."""
    __tablename__ = "notificaciones_ciudadanas"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    creada_en: Mapped[datetime] = _fecha()
    barrio: Mapped[str | None] = mapped_column(String(100))
    tipo_amenaza: Mapped[str | None] = mapped_column(String(40))
    nivel_amenaza: Mapped[str | None] = mapped_column(String(20))
    titulo: Mapped[str] = mapped_column(String(200))
    mensaje: Mapped[str] = mapped_column(Text)
    simulada: Mapped[bool] = mapped_column(Boolean, default=True)
    leida_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RegistroCiudadano(Base):
    """Un registro por cuenta creada, para limitar los registros por IP."""
    __tablename__ = "registros_ciudadano"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ip: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    __table_args__ = (Index("ix_registros_ciudadano_ip_fecha", "ip", "fecha"),)


class Seguimiento(Base):
    __tablename__ = "seguimiento"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_inmueble: Mapped[str] = mapped_column(ForeignKey("inmuebles.id_inmueble"), index=True)
    estado: Mapped[str] = mapped_column(String(60))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    nota: Mapped[str | None] = mapped_column(Text)


class Parametro(Base):
    __tablename__ = "parametros"
    clave: Mapped[str] = mapped_column(String(80), primary_key=True)
    valor = mapped_column(JSON)
    actualizado_en: Mapped[datetime] = _fecha()
    usuario_id: Mapped[int | None] = mapped_column(Integer)


class ParametroHistorial(Base):
    __tablename__ = "parametros_historial"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clave: Mapped[str] = mapped_column(String(80), index=True)
    valor_anterior = mapped_column(JSON)
    valor_nuevo = mapped_column(JSON)
    fecha: Mapped[datetime] = _fecha()
    usuario_id: Mapped[int | None] = mapped_column(Integer)


class VersionDatos(Base):
    __tablename__ = "versiones_datos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[datetime] = _fecha()
    usuario_id: Mapped[int | None] = mapped_column(Integer)
    origen: Mapped[str] = mapped_column(String(200))
    detalle = mapped_column(JSON)


class IntentoLogin(Base):
    """Intentos de inicio de sesión fallidos (límite por usuario e IP)."""
    __tablename__ = "intentos_login"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(60))
    ip: Mapped[str] = mapped_column(String(64))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    __table_args__ = (Index("ix_intentos_login_clave", "username", "ip", "fecha"),)


class Asignacion(Base):
    """Zona asignada a un técnico (F8): define qué inmuebles ve en su lista de campo."""
    __tablename__ = "asignaciones"
    __table_args__ = (UniqueConstraint("usuario_id", "id_zona"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    id_zona: Mapped[str] = mapped_column(String(20), index=True)
    creado_en: Mapped[datetime] = _fecha()
    creado_por: Mapped[int | None] = mapped_column(Integer)


class Visita(Base):
    """Versión de una visita de campo (DR-004). Solo se agrega; la foto no se guarda, solo su huella."""
    __tablename__ = "visitas"
    __table_args__ = (UniqueConstraint("id_visita", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_visita = mapped_column(Uuid, index=True)
    version: Mapped[int] = mapped_column(Integer)
    id_inmueble: Mapped[str] = mapped_column(ForeignKey("inmuebles.id_inmueble"), index=True)
    tecnico: Mapped[str] = mapped_column(String(60))
    fecha_hora: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    latitud: Mapped[float | None] = mapped_column(Float)
    longitud: Mapped[float | None] = mapped_column(Float)
    material_predominante: Mapped[str] = mapped_column(String(60))
    estado_estructural: Mapped[str] = mapped_column(String(20))
    tipo_ocupacion: Mapped[str] = mapped_column(String(40))
    estado_seguimiento: Mapped[str] = mapped_column(String(60))
    observaciones: Mapped[str | None] = mapped_column(String(1000))
    tiene_foto: Mapped[bool] = mapped_column(Boolean, default=False)
    foto_sha256: Mapped[str | None] = mapped_column(String(64))
    recibido_en: Mapped[datetime] = _fecha()
