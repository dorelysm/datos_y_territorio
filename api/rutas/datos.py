"""Carga de datos nuevos por el administrador (FR-035)."""
from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from api import bitacora, recalculo
from api.carga import CLAVE_DESACTUALIZADO, cargar
from api.config import RAIZ, Settings
from api.db import get_db
from api.modelos import Parametro, Usuario, ahora
from api.seguridad import get_settings_app, ip_cliente, requiere_rol

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["administración"])

MAX_BYTES = 20 * 1024 * 1024
# Nombre esperado -> tipos de contenido aceptados
TIPOS_CSV = {"text/csv", "application/csv", "application/vnd.ms-excel", "text/plain", "application/octet-stream"}
TIPOS_GEOJSON = {"application/geo+json", "application/json", "text/plain", "application/octet-stream"}
ARCHIVOS = {
    "inmuebles.csv": TIPOS_CSV, "hogares.csv": TIPOS_CSV, "eventos_historicos.csv": TIPOS_CSV,
    "estaciones_lluvia.csv": TIPOS_CSV, "lluvia_horaria_sep2026.csv": TIPOS_CSV,
    "costos_referencia.csv": TIPOS_CSV, "zonas_amenaza.geojson": TIPOS_GEOJSON,
}
DIR_RAW = RAIZ / "data" / "raw"


def _guardar(archivo: UploadFile, destino: Path) -> None:
    total = 0
    with destino.open("wb") as f:
        while bloque := archivo.file.read(1024 * 1024):
            total += len(bloque)
            if total > MAX_BYTES:
                raise HTTPException(status_code=413, detail=f"'{archivo.filename}' supera el máximo de 20 MB.")
            f.write(bloque)


@router.post("/datos", summary="Cargar archivos de datos nuevos",
             description="Rol requerido: administrador. Exige X-CSRF-Token. Multipart con uno o más de: "
             + ", ".join(ARCHIVOS) + " (máx. 20 MB cada uno). Los archivos que no se envían se toman de "
             "los datos actuales (máximo 7 archivos). Valida el esquema (422 con el archivo y la columna si falla), corre la "
             "limpieza, carga la base en una sola transacción y registra la versión. Nunca modifica data/raw. Deja los resultados y el plan marcados como desactualizados (409).")
def subir(request: Request, archivos: list[UploadFile] = File(...), db: Session = Depends(get_db),
          admin: Usuario = Depends(requiere_rol("administrador")),
          settings: Settings = Depends(get_settings_app)):
    from pipeline import limpieza  # import perezoso: carga geopandas

    nombres = [a.filename for a in archivos]
    if len(nombres) > len(ARCHIVOS):
        raise HTTPException(status_code=422, detail=f"Máximo {len(ARCHIVOS)} archivos por carga.")
    if len(set(nombres)) != len(nombres):
        raise HTTPException(status_code=422, detail="Hay archivos repetidos en la carga.")
    for a in archivos:
        if a.filename not in ARCHIVOS:
            raise HTTPException(status_code=422, detail=f"Archivo no esperado: '{a.filename}'. "
                                "Los permitidos son: " + ", ".join(ARCHIVOS) + ".")
        if (a.content_type or "").split(";")[0].strip().lower() not in ARCHIVOS[a.filename]:
            raise HTTPException(status_code=422, detail=f"Tipo de contenido no válido para '{a.filename}'.")
    with tempfile.TemporaryDirectory(prefix="carga_datos_") as tmp:
        raw, procesados = Path(tmp) / "raw", Path(tmp) / "processed"
        raw.mkdir()
        for nombre in ARCHIVOS:
            if nombre not in nombres and (DIR_RAW / nombre).exists():
                shutil.copyfile(DIR_RAW / nombre, raw / nombre)
        for a in archivos:
            _guardar(a, raw / a.filename)
        try:
            limpieza.main(raw_dir=raw, out_dir=procesados, docs_dir=None)
        except limpieza.EsquemaError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:  # archivo ilegible o con valores imposibles de procesar
            logger.exception("Falló la limpieza de los archivos cargados")
            raise HTTPException(status_code=422, detail="No se pudo procesar los archivos: revisa que "
                                "tengan el formato y los valores del reto.") from exc
        if (raw / "costos_referencia.csv").exists():
            shutil.copyfile(raw / "costos_referencia.csv", procesados / "costos_referencia.csv")
        try:
            # Todo en una sola transacción: datos, versión, bitácora y marca de resultados obsoletos.
            conteos = cargar(db, settings, procesados, origen="api.admin.datos", usuario_id=admin.id,
                             archivos=sorted(nombres), confirmar=False)
            if set(nombres) - {"costos_referencia.csv"}:
                # Los resultados y el plan se calcularon con los datos anteriores: quedan marcados como
                # desactualizados (409 en /api/resultados y /api/plan) hasta que se recarguen nuevos.
                db.merge(Parametro(clave=CLAVE_DESACTUALIZADO, valor={"desde": ahora().isoformat()}))
            bitacora.registrar(db, "carga_datos", usuario_id=admin.id, objeto=", ".join(sorted(nombres)),
                               ip=ip_cliente(request, settings))
            db.commit()
        except Exception:
            db.rollback()
            raise
    recalculo.ejecutar("carga de datos")
    return {"detalle": "Datos cargados.", "archivos": sorted(nombres), "conteos": conteos}
