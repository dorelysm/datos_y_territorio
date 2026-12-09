"""Recomendaciones ciudadanas estáticas por tipo y nivel de amenaza (texto en un solo módulo)."""
from __future__ import annotations

EMERGENCIA = "Recuerda: en emergencia, llama al 123."

POR_TIPO: dict[str, list[str]] = {
    "inundacion": [
        "Ten a mano un maletín con documentos, linterna, agua y medicinas.",
        "Identifica la ruta de evacuación hacia un lugar alto y un punto de encuentro con tu familia.",
        "No cruces calles o cauces con agua en movimiento, ni a pie ni en vehículo.",
        "Mantén limpios los desagües y canales cercanos a tu vivienda.",
    ],
    "deslizamiento": [
        "Observa grietas nuevas en paredes, pisos o el terreno y repórtalas a Gestión del Riesgo.",
        "Evita cortar el talud o acumular escombros y agua en la ladera.",
        "Con lluvias fuertes y prolongadas, prepárate para salir de la vivienda por la ruta segura.",
        "Ten a mano un maletín con documentos, linterna, agua y medicinas.",
    ],
    "incendio_forestal": [
        "No hagas quemas ni dejes fuego, vidrios o colillas cerca de la vegetación.",
        "Mantén despejado de maleza seco el entorno de tu vivienda.",
        "Si ves humo o fuego en la vegetación, avisa de inmediato y aléjate en dirección contraria al viento.",
        "Ten a mano un maletín con documentos, linterna, agua y medicinas.",
    ],
}

GENERALES = ["Infórmate en los canales oficiales de la Alcaldía y de Gestión del Riesgo."]

POR_NIVEL: dict[str, str] = {
    "alta": "Tu zona tiene amenaza alta: prepara hoy tu plan familiar de evacuación y pide orientación a Gestión del Riesgo.",
    "media": "Tu zona tiene amenaza media: revisa tu plan familiar y las rutas de evacuación.",
    "baja": "Tu zona tiene amenaza baja: aun así, conoce las rutas de evacuación y los números de emergencia.",
}


def recomendaciones(tipo_amenaza: str | None, nivel_amenaza: str | None) -> list[str]:
    """Lista de recomendaciones; siempre termina con el número de emergencias."""
    textos: list[str] = []
    if nivel_amenaza in POR_NIVEL:
        textos.append(POR_NIVEL[nivel_amenaza])
    textos.extend(POR_TIPO.get(tipo_amenaza or "", []))
    textos.extend(GENERALES)
    textos.append(EMERGENCIA)
    return textos
