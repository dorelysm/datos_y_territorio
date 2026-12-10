# Preguntas para la mentoría

Cada pregunta indica qué decisión desbloquea. Las fuentes están en `idea.md` y `docs/srs`.

## 1. Canal oficial de alertas

**1.1 ¿La Oficina de Gestión del Riesgo de Barranquilla tiene un canal oficial de alertas (WhatsApp, Telegram, SMS)?**
Contexto: no encontramos uno público (`idea.md` §10). Hoy la alerta por lluvia es un mensaje simulado.
Desbloquea: a qué canal real apunta la alerta y qué texto de integración va en el documento de integración.

**1.2 ¿Quién puede emitir una alerta a la comunidad y con qué umbral de lluvia?**
Contexto: usamos el umbral de lluvia horaria por estación del sample, sin respaldo oficial.
Desbloquea: si el sistema envía alertas o solo las propone a un funcionario.

**1.3 ¿Podemos enlazar la línea 123 y la línea 195 en las fichas y alertas?**
Contexto: están en la tabla de integraciones de `idea.md` §10.
Desbloquea: el texto final de contacto en la ficha familiar.

## 2. Observatorio virtual

**2.1 ¿Qué es hoy el "observatorio virtual" de su informe de 2023 y sigue en funcionamiento?**
Contexto: lo menciona el informe de gestión y no encontramos su estado.
Desbloquea: si lo citamos como sistema existente o como trabajo futuro.

**2.2 ¿Tiene datos o una API que podamos consumir?**
Contexto: hoy solo usamos el sample y datos abiertos.
Desbloquea: si el documento de integración propone conectarlo.

## 3. Validación del modelo de riesgo

**3.1 ¿Son razonables los pesos internos de cada componente?**
Contexto: son criterio experto (`idea.md` §4, `docs/srs` FR-047). Ejemplo: SISBÉN pesa 30 % de la vulnerabilidad social.
Desbloquea: fijar pesos definitivos (T-14).

**3.2 ¿Son adecuados los umbrales de nivel (bajo, medio, alto, crítico)?**
Contexto: se calibraron con la distribución del sample.
Desbloquea: los cortes que muestran la interfaz y el plan.

**3.3 ¿Es válida la fórmula de amenaza A = 0,40 A0 + 0,30 F + 0,30 I?**
Contexto: es una propuesta metodológica por validar (`docs/metodologia_puntaje_borrador.md`). Evita sumar variables ya incluidas en el mapa para no contar dos veces.
Desbloquea: usar el nivel del mapa o reconstruir la amenaza con variables específicas.

**3.4 ¿Cuándo corresponde reubicar? ¿Sirven los criterios pendiente mayor a 45 % o menos de 30 m del cauce?**
Contexto: son supuestos nuestros; la declaratoria de riesgo no mitigable la hace la entidad.
Desbloquea: la regla de "reubicar" y su estado "pendiente de concepto técnico".

## 4. Otros supuestos abiertos

**4.1 ¿Es aceptable que la consulta ciudadana por dirección muestre nivel, amenaza y recomendaciones?**
Contexto: riesgo de privacidad aceptado por el equipo, con límite de consultas y bitácora (`idea.md` §6).
Desbloquea: mantener o restringir la búsqueda por dirección.

**4.2 ¿Qué fuente usamos para los costos de referencia de mitigar y reubicar?**
Contexto: `costos_referencia.csv` y metros lineales estimados por zona son supuestos documentados.
Desbloquea: la comparación mitigar vs. reubicar.

**4.3 ¿Podemos cargar los barrios del POT desde datos.gov.co para validar nombres de barrio?**
Contexto: IR-006 del SRS; hoy validamos contra el GeoJSON de zonas.
Desbloquea: la vista ciudadana por barrio.

**4.4 ¿Hay una forma oficial de cruzar con catastro (UBIBAQ) y SISBÉN?**
Contexto: es trabajo futuro y parte del entregable 4 (documento de integración).
Desbloquea: el contenido del documento de integración.
