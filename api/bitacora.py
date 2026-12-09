"""Bitácora de accesos sensibles (DR-005): registro y retención de 12 meses."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session, sessionmaker

from api.modelos import Bitacora, ahora

RETENCION_DIAS = 365


def registrar(db: Session, accion: str, *, usuario_id: int | None = None, objeto: str | None = None,
              ip: str | None = None, detalle: str | None = None) -> None:
    db.add(Bitacora(accion=accion, usuario_id=usuario_id, objeto=(objeto or None) and objeto[:200],
                    ip=ip, detalle=detalle))
    db.commit()


def purgar(fabrica: sessionmaker[Session], dias: int = RETENCION_DIAS) -> int:
    """Borra las entradas con más de `dias` días (12 meses por defecto). Devuelve cuántas borró."""
    with fabrica() as db:
        n = db.execute(delete(Bitacora).where(Bitacora.fecha < ahora() - timedelta(days=dias))).rowcount
        db.commit()
        return n
