"""Gancho de recálculo del modelo de riesgo (F1).

Se llama tras cada carga de datos, de visitas de campo y de cambios de parámetros: reejecuta
pipeline.modelo, reemplaza resultados_riesgo y quita la marca de «resultados desactualizados».
Justo después recalcula el plan de prevención (F2, pipeline.plan) con el mismo cerrojo y quita la marca de plan desactualizado.
"""
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)

_CERROJO = threading.Lock()  # un recálculo a la vez por proceso; si está ocupado, no se encola otro


def _marcar_desactualizado(fabrica) -> None:
    from api.carga import CLAVE_DESACTUALIZADO
    from api.modelos import Parametro, ahora
    with fabrica() as db:
        db.merge(Parametro(clave=CLAVE_DESACTUALIZADO, valor={"desde": ahora().isoformat()}))
        db.commit()


def recalcular(motivo: str) -> bool:
    """Ejecuta el modelo (corrida ligera: sin bootstrap ni validación con eventos retenidos) con la
    configuración y la base del entorno. Devuelve True si recalculó; False si ya había otro recálculo en
    curso (los resultados quedan marcados como desactualizados). Cada corrida queda en la bitácora."""
    from api import bitacora
    from api.config import get_settings
    from api.db import crear_fabrica, crear_motor
    from pipeline import modelo, plan as plan_f2

    settings = get_settings()
    motor = crear_motor(settings)
    fabrica = crear_fabrica(motor)
    if not _CERROJO.acquire(blocking=False):
        try:
            _marcar_desactualizado(fabrica)
        finally:
            motor.dispose()
        logger.warning("Recálculo omitido (%s): ya hay uno en curso", motivo)
        return False
    try:
        try:
            with fabrica() as db:
                df = modelo.calcular(db, settings, ligero=True)
                modelo.guardar(db, df, directorio=None)  # solo la base: en el servidor no hay disco escribible
                meta = df.attrs["meta"]
                bitacora.registrar(db, "modelo_recalculo", objeto=motivo,
                                   detalle=f"n={len(df)}; w1={meta['w1_usado']:.3f}; w2={meta['w2_usado']:.3f}")
                db.commit()
            try:
                with fabrica() as db:
                    plan = plan_f2.calcular_plan(db, settings, df)
                    plan_f2.guardar_plan(db, plan, directorio=None)
                    t = plan.attrs["resumen"]["totales"]
                    bitacora.registrar(db, "plan_recalculo", objeto=motivo,
                                       detalle=f"grupos={t['grupos']}; criticos {t['criticos_antes']}->{t['criticos_despues']}")
                    db.commit()
            except Exception:
                logger.exception("Falló el recálculo del plan (%s); el plan queda marcado como desactualizado", motivo)
                raise
        except Exception:
            try:
                with fabrica() as db:
                    bitacora.registrar(db, "modelo_recalculo_fallo", objeto=motivo,
                                       detalle="El recálculo falló; ver los registros del servidor.")
                    db.commit()
            except Exception:
                logger.exception("No se pudo registrar el fallo del recálculo")
            raise
    finally:
        _CERROJO.release()
        motor.dispose()
    logger.info("Modelo recalculado (%s): %d inmuebles", motivo, len(df))
    return True


def ejecutar(motivo: str) -> bool:
    """Llama al gancho sin propagar errores: un fallo del recálculo, ya confirmado el cambio, no debe dar 500.
    Las rutas deben llamarlo como `recalculo.ejecutar(...)` (por módulo) para poder sustituir el gancho."""
    try:
        return bool(recalcular(motivo))
    except Exception:
        logger.exception("Falló el recálculo (%s)", motivo)
        return False
