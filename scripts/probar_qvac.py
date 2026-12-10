r"""Sonda manual del servidor QVAC REAL. La ejecuta la persona del equipo; no forma parte de las pruebas.

    .venv\Scripts\python scripts\probar_qvac.py

Lee QVAC_BASE_URL, QVAC_API_KEY, QVAC_MODEL y QVAC_CA_BUNDLE con Settings() (que carga el .env por su cuenta).
Usa ClienteQvac, así que se ejercita el mismo TLS/CA que usa Atlas. Solo envía preguntas sintéticas: ningún dato
del proyecto. Imprime únicamente información no secreta (estado, modelo, latencia, finish_reason, tipo de error);
nunca la clave, ni su longitud ni su prefijo. Código de salida 0 solo si (b) y (c) salen bien."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from api.asistente.cliente import ClienteQvac, ServicioNoDisponible  # noqa: E402
from api.config import Settings  # noqa: E402

HORA = {"type": "function", "function": {
    "name": "obtener_hora", "description": "Devuelve la hora actual de Bogotá.",
    "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}}


def mostrar(etiqueta: str, ok: bool, **datos) -> bool:
    extra = " ".join(f"{k}={v}" for k, v in datos.items())
    print(f"[{'OK' if ok else 'FALLO'}] {etiqueta} {extra}".rstrip())
    return ok


def completar(cliente: ClienteQvac, mensajes, herramientas):
    """Una llamada; devuelve (mensaje | None, milisegundos, error | None). Nunca imprime cabeceras ni la clave."""
    t = time.monotonic()
    try:
        m = cliente.completar(mensajes, herramientas)
        return m, int((time.monotonic() - t) * 1000), None
    except ServicioNoDisponible as exc:
        return None, int((time.monotonic() - t) * 1000), f"{type(exc).__name__}: {exc.mensaje}"


def sonda_modelos(settings: Settings, cliente: ClienteQvac) -> None:
    """(a) GET {base}/models, si existe. Solo informativo."""
    url = settings.QVAC_BASE_URL.strip().rstrip("/") + "/models"
    t = time.monotonic()
    try:
        r = cliente._http.get(url, headers={"Authorization": f"Bearer {cliente._clave}"})
        ids = []
        try:
            ids = [str(m.get("id")) for m in r.json().get("data", [])][:10]
        except (ValueError, AttributeError, TypeError):
            pass
        mostrar("(a) GET /models", r.status_code == 200, estado=r.status_code, ms=int((time.monotonic() - t) * 1000),
                modelos=ids or "-")
    except httpx.HTTPError as exc:
        mostrar("(a) GET /models", False, error=type(exc).__name__)


def main() -> int:
    settings = Settings()
    if not settings.qvac_configurado:
        print("QVAC no está configurado: define QVAC_BASE_URL y QVAC_API_KEY en el .env.")
        return 2
    print(f"Servidor: {settings.QVAC_BASE_URL.strip()}  modelo: {settings.QVAC_MODEL}  "
          f"CA propia: {'sí' if settings.QVAC_CA_BUNDLE.strip() else 'no'}")
    cliente = ClienteQvac(settings)
    try:
        sonda_modelos(settings, cliente)

        m, ms, err = completar(cliente, [{"role": "user", "content": "Responde solo: ok"}], [])
        ok_b = mostrar("(b) chat simple", m is not None, ms=ms, finish_reason=(m or {}).get("_finish_reason"),
                       error=err or "-", texto=repr(str((m or {}).get("content"))[:80]))

        mensajes = [{"role": "system", "content": "Usa la herramienta cuando necesites datos."},
                    {"role": "user", "content": "¿Qué hora es ahora en Bogotá? Usa la herramienta obtener_hora."}]
        m, ms, err = completar(cliente, mensajes, [HORA])
        llamadas = (m or {}).get("tool_calls") or []
        ok_c = mostrar("(c1) con herramienta", m is not None and bool(llamadas), ms=ms,
                       finish_reason=(m or {}).get("_finish_reason"), tool_calls=len(llamadas), error=err or "-")
        if ok_c:
            ll = llamadas[0]
            mensajes += [{"role": "assistant", "content": m.get("content") or "", "tool_calls": llamadas},
                         {"role": "tool", "tool_call_id": str(ll.get("id", "")), "content": json.dumps({"hora": "10:30"})}]
            m2, ms, err = completar(cliente, mensajes, [HORA])
            ok_c = mostrar("(c2) respuesta tras la herramienta", m2 is not None and bool(m2.get("content")), ms=ms,
                           finish_reason=(m2 or {}).get("_finish_reason"), error=err or "-",
                           texto=repr(str((m2 or {}).get("content"))[:120]))

        m, ms, err = completar(cliente, [{"role": "user", "content": "Di la palabra: listo"}], [])
        mostrar("(d) sin tools en el cuerpo", m is not None, ms=ms, finish_reason=(m or {}).get("_finish_reason"),
                error=err or "-")
    finally:
        cliente.cerrar()
    return 0 if ok_b and ok_c else 1


if __name__ == "__main__":
    raise SystemExit(main())
