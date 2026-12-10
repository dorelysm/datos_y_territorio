"""Cliente del servidor QVAC de la organización (API compatible con OpenAI: POST {base}/chat/completions).

Es la única salida de inferencia de la aplicación. No registra el contenido de los mensajes ni la clave:
solo estado, duración, modelo y nombres de herramientas."""
from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from api.config import Settings

logger = logging.getLogger(__name__)


class ServicioNoDisponible(Exception):
    """QVAC no está configurado, no responde o devolvió un error. `tiempo_agotado` distingue el 504."""

    def __init__(self, mensaje: str, *, tiempo_agotado: bool = False):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.tiempo_agotado = tiempo_agotado


MSG_NO_DISPONIBLE = "El asistente no está disponible"
MSG_TARDO = "El asistente tardó demasiado en responder. Intenta de nuevo."
MSG_OCUPADO = "El asistente está ocupado. Intenta en un momento."


class ClienteQvac:
    def __init__(self, settings: Settings, transporte: httpx.BaseTransport | None = None):
        if not settings.qvac_configurado:
            raise ServicioNoDisponible(MSG_NO_DISPONIBLE)
        self.modelo = settings.QVAC_MODEL
        self._url = settings.QVAC_BASE_URL.strip().rstrip("/") + "/chat/completions"
        self._clave = settings.QVAC_API_KEY.get_secret_value().strip()
        # verify: ruta de CA propia si se configuró; si no, verificación estándar. Nunca False.
        verify: Any = settings.QVAC_CA_BUNDLE.strip() or True
        self._lectura = float(settings.QVAC_TIMEOUT_SECONDS)
        self._http = httpx.Client(timeout=httpx.Timeout(self._lectura, connect=5), verify=verify,
                                  transport=transporte, trust_env=False)

    def cerrar(self) -> None:
        self._http.close()

    def completar(self, mensajes: list[dict], herramientas: list[dict], restante: float | None = None) -> dict:
        """Una ronda de chat/completions. Devuelve el `message` del asistente (con `tool_calls` o `content`)."""
        cuerpo: dict[str, Any] = {"model": self.modelo, "messages": mensajes, "temperature": 0.1}
        if herramientas:  # los servidores estrictos rechazan `tools: []`: sin herramientas se omiten ambas claves
            cuerpo["tools"] = herramientas
            cuerpo["tool_choice"] = "auto"
        cabeceras = {"Authorization": f"Bearer {self._clave}", "Content-Type": "application/json"}
        inicio = time.monotonic()
        lectura = self._lectura if restante is None else min(self._lectura, restante)
        if lectura <= 0:
            raise ServicioNoDisponible(MSG_TARDO, tiempo_agotado=True)
        tiempo = httpx.Timeout(lectura, connect=min(5, lectura))
        respuesta = None
        for intento in (1, 2):  # un solo reintento, y solo si no se pudo conectar
            try:
                respuesta = self._http.post(self._url, json=cuerpo, headers=cabeceras, timeout=tiempo)
                break
            except httpx.ConnectError:
                if intento == 2:
                    logger.warning("QVAC: sin conexión (modelo=%s)", self.modelo)
                    raise ServicioNoDisponible(MSG_NO_DISPONIBLE) from None
            except httpx.TimeoutException:
                logger.warning("QVAC: tiempo agotado (modelo=%s)", self.modelo)
                raise ServicioNoDisponible(MSG_TARDO, tiempo_agotado=True) from None
            except httpx.HTTPError as exc:
                logger.warning("QVAC: error de red %s (modelo=%s)", type(exc).__name__, self.modelo)
                raise ServicioNoDisponible(MSG_NO_DISPONIBLE) from None
        ms = int((time.monotonic() - inicio) * 1000)
        logger.info("QVAC: estado=%s duracion_ms=%s modelo=%s", respuesta.status_code, ms, self.modelo)
        if respuesta.status_code != 200:
            raise ServicioNoDisponible(MSG_NO_DISPONIBLE)
        try:
            mensaje = respuesta.json()["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise ServicioNoDisponible(MSG_NO_DISPONIBLE) from None
        if not isinstance(mensaje, dict):
            raise ServicioNoDisponible(MSG_NO_DISPONIBLE)
        mensaje["_finish_reason"] = (respuesta.json()["choices"][0].get("finish_reason") or "")
        return mensaje
