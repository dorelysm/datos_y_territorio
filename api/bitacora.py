"""Bitácora de accesos sensibles (DR-005): registro y retención de 12 meses."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session, sessionmaker

from api.modelos import Bitacora, ConsultaDireccion, IntentoLogin, Sesion, ahora

RETENCION_DIAS = 365


def registrar(db: Session, accion: str, *, usuario_id: int | None = None, objeto: str | None = None,
              ip: str | None = None, detalle: str | None = None) -> None:
    """Añade la entrada a la transacción del llamador: se confirma junto con el cambio auditado."""
    db.add(Bitacora(accion=accion, usuario_id=usuario_id, objeto=(objeto or None) and objeto[:200],
                    ip=ip, detalle=detalle))


def purgar(fabrica: sessionmaker[Session], dias: int = RETENCION_DIAS) -> int:
    """Borra las entradas de bitácora con más de `dias` días (12 meses por defecto), y también el
    historial de consultas por dirección (> 2 h), las sesiones vencidas y los intentos de login
    (> 1 día). Devuelve cuántas entradas de bitácora borró."""
    ahora_ = ahora()
    with fabrica() as db:
        n = db.execute(delete(Bitacora).where(Bitacora.fecha < ahora_ - timedelta(days=dias))).rowcount
        db.execute(delete(ConsultaDireccion).where(ConsultaDireccion.fecha < ahora_ - timedelta(hours=2)))
        db.execute(delete(Sesion).where(Sesion.expira_en < ahora_))
        db.execute(delete(IntentoLogin).where(IntentoLogin.fecha < ahora_ - timedelta(days=1)))
        db.commit()
        return n
