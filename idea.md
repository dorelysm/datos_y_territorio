# Datos y territorio — Barranquilla

Herramienta web para que el equipo de prevención del riesgo **clasifique el riesgo de cada inmueble con un modelo explicable** y **genere un plan de prevención por zona** (qué medida, en qué orden y cuánto baja el riesgo) frente a tres amenazas: inundación por desbordamiento, deslizamiento e incendio de cobertura vegetal.

> Los datos del reto son **sintéticos** (barrios, zonas, inmuebles, hogares y eventos inventados), ubicados sobre Barranquilla. No representan ningún mapa oficial de amenaza. Esto se dice en la app y en el pitch.

El proyecto se presenta a **dos retos** con la misma base:
- **Hackatón Territorios Inteligentes — "Territorio Previene"**: modelo de riesgo explicable y plan de prevención por zona (secciones 1–8).
- **Tether Caribe Hack 2026 — QVAC "Sé tu propio Centro de Datos"**: capa de IA con QVAC (servidor de la organización) y sincronización P2P con Pears (sección 9).

Antecedentes en [docs/antecedentes.md](docs/antecedentes.md); todas las fuentes en [docs/referencias.md](docs/referencias.md).

Preguntas que la herramienta responde en pocos minutos:
1. ¿Qué zonas atiendo primero, con qué medida y por qué?
2. ¿Cuántos inmuebles críticos (y cuántas personas vulnerables) bajarían de nivel si se ejecuta el plan?

---

## 1. Funcionalidades

### Obligatorias (alcance del reto)
- **Carga y limpieza de datos**, con un reporte visible de los errores encontrados y cómo se trataron (sección 3).
- **Mapa interactivo** (Leaflet + OpenStreetMap): polígonos de amenaza alta/media, cauces, inmuebles coloreados por nivel de riesgo y eventos históricos (con capa de calor de concentración por zona). Los niveles usan el **semáforo** que en Barranquilla ya se asocia al peligro de los arroyos: rojo (crítico), naranja (alto), amarillo (medio), verde (bajo).
- **Modelo de riesgo explicable**: puntaje 0–100 y nivel (crítico, alto, medio, bajo) por inmueble (sección 4).
- **Matriz de riesgo** amenaza × vulnerabilidad (3×3) con el conteo de inmuebles y personas en cada celda.
- **Lista priorizada de inmuebles** con filtros por localidad, barrio, zona y tipo de amenaza.
- **Ficha explicativa por inmueble**: puntaje, nivel y las variables que más subieron el puntaje.
- **Plan de prevención por zona**: medida, inmuebles y personas cubiertas, orden de intervención y regla que justifica cada decisión (sección 5).
- **Indicadores y metas**: inmuebles y personas por nivel; menores de 5, adultos mayores y personas con discapacidad en riesgo crítico; meta de reducción antes/después del plan.
- **Cuatro roles**: administrador, analista de riesgo y técnico de campo con inicio de sesión, y ciudadano sin inicio de sesión (sección 6).

### Bonus (en orden de prioridad)
1. **Costeo del plan y comparación mitigar vs. reubicar** con `costos_referencia.csv`.
2. **Alerta por lluvia**: cuando la lluvia horaria de una estación supera el umbral de sus zonas (`lluvia_horaria_sep2026.csv`), con reproducción de septiembre 2026.
3. **Notificaciones simuladas** por zona y por hogar (solo hogares con `acepta_notificaciones = True`), por el canal preferido.
4. **Ficha imprimible para la familia**: nivel de riesgo y qué hacer.
5. **Pronóstico externo** con la API gratuita de Open-Meteo para Barranquilla (citada en la documentación).
6. Enlace secundario a la página de gestión del riesgo de la Alcaldía, como información complementaria (no reemplaza el plan que genera la herramienta).

### Fuera de alcance
Imágenes satelitales o de drones, integración real con sistemas institucionales y uso de datos personales reales. Se mencionan como evolución en el documento de integración.

---

## 2. Arquitectura

| Capa | Tecnología | Por qué |
|---|---|---|
| Procesamiento | Python (pandas, geopandas/shapely) | Limpieza, modelo y plan reproducibles en scripts |
| API | FastAPI (REST + GeoJSON, documentación OpenAPI automática) | Interoperabilidad: catastro, SISBÉN y POT pueden consumirla |
| Frontend | HTML + JavaScript + Leaflet (OSM) | Liviano, sin licencias, fácil de mantener |
| Datos | PostgreSQL + PostGIS | Consultas geográficas y crecimiento a toda la ciudad |
| Despliegue | **Railway**: dos servicios: un servicio web (FastAPI sirve la API y el frontend compilado desde el mismo dominio) y la base de datos | Bajo costo, despliegue sencillo, URL pública para el jurado |
| IA | **Servidor QVAC de la organización** (Qwen, API compatible con OpenAI y con tool calls); el equipo ya tiene la API key | Inferencia con QVAC sin depender del hardware del equipo (sección 9) |
| P2P | Pears (Pear runtime, Hypercore, Autobase, Hyperdrive) | Visitas de campo sin conexión, distribución de la app y datos compartidos entre entidades (sección 9) |

> Decisión del 9 de diciembre de 2026: se descarta la ejecución local y Holesail queda como trabajo futuro. La aplicación va en Railway y la IA en el servidor QVAC de la organización, opción que el reto QVAC permite de forma explícita. Ajuste del mismo día: el backend y el frontend van en un solo servicio web; la base de datos sigue aparte, sin dominio público.

Estructura propuesta:
```
data/raw/            sample original (sin modificar)
data/processed/      datos limpios, resultados del modelo y del plan
pipeline/            limpieza.py, modelo.py, plan.py, costos.py
api/                 FastAPI: endpoints por rol
web/                 mapa y vistas (funcionario / público)
asistente/           cliente QVAC, definición de herramientas (tool calls), plantillas de ficha y alertas
campo/               app Pear de visitas de campo (offline + sincronización P2P)
docs/                modelo, plan, integración (≤ 3 páginas), pitch
```

Salidas clave: `resultados_riesgo.csv` (id_inmueble, puntaje, nivel, posición en la priorización), `plan_prevencion.csv` y `reporte_limpieza.md`.

---

## 3. Limpieza de datos

| Problema | Tratamiento |
|---|---|
| 5 filas duplicadas | Se quitan los duplicados por `id_inmueble`; se reportan |
| 3 inmuebles con lat/lon invertidas | Se detectan (latitud fuera de 10.8–11.1) y se intercambian |
| 6 barrios en MAYÚSCULAS | Se normalizan (formato título, sin espacios sobrantes) y se validan contra los barrios del GeoJSON |
| Vacíos en material (15) y estado estructural (22) | Se imputan con un valor **conservador** (el más frecuente de la zona) y se marcan `dato_imputado = True`; el inmueble queda con visita técnica prioritaria |
| 41 construcciones de 2026 en zona de amenaza | Se marcan `construccion_nueva`; si no tienen visita, `sin_visita = True` → alimentan la medida "vigilar y controlar la ocupación" |
| Validaciones extra | `num_personas` del inmueble = suma de `hogares.csv`; el punto cae dentro del polígono de su zona; nivel de amenaza consistente con el polígono |

---

## 4. Modelo de riesgo (estadístico y explicable)

```
Riesgo = Amenaza × (w1 · Vulnerabilidad física + w2 · Vulnerabilidad social) × Exposición
```
Cada componente va de 0 a 1 y `w1 + w2 = 1`, así que el riesgo también va de 0 a 1; se multiplica por 100 para mostrarlo de 0 a 100. **w1 y w2 se estiman con los datos** (ver "Estimación de w1 y w2"); los pesos internos de cada componente son criterio experto y se validan en la mentoría 1.

**Estimación de w1 y w2**
1. **Variable objetivo**: `eventos_previos` del inmueble (emergencias registradas en él, 2015–2026), que mide el daño ocurrido.
2. **Evitar circularidad**: para estimar, se calculan los componentes **sin** `eventos_previos` en la vulnerabilidad física y **sin** el historial de la zona en la amenaza. Si no, el modelo "aprende" la respuesta que ya le dimos.
3. **Ajuste que respeta la ecuación**: regresión de Poisson con dos variables, `A·VF·E` y `A·VS·E`, con coeficientes no negativos. Entonces `w1 = β1 / (β1 + β2)` y `w2 = β2 / (β1 + β2)`. El modelo final es exactamente la ecuación del reto, solo que con pesos estimados.
4. **Validación**: validación cruzada de 5 bloques (correlación de Spearman entre puntaje y eventos; AUC para "tuvo al menos un evento"), intervalos de confianza de w1 con 1.000 remuestreos (bootstrap) y análisis de sensibilidad: cuánto cambia el orden de las zonas si w1 varía entre 0,3 y 0,8.
5. **Piso normativo para w2**: los eventos miden si algo ocurrió, y eso depende más de la amenaza y la vivienda que de quién vive en ella. Por eso w2 podría salir cercano a 0 aunque la vulnerabilidad social sí agrava el impacto. Si w2 estimado < 0,3, se fija en 0,3 por el enfoque de la Ley 1523 y del reto en población vulnerable, y se documenta la diferencia entre el valor estimado y el usado.
6. **Advertencia**: los datos son sintéticos, así que los pesos estimados reflejan cómo se generó el sample. En operación real se reestimarían con datos de la entidad.

**Casos de verificación**: se calculan a mano 3 o 4 inmuebles (uno por tipo de amenaza y uno sin personas) como valores esperados de las pruebas.

**Amenaza (A)**
- 50 %: nivel del sitio (alta 1,0 · media 0,6 · baja 0,3).
- 30 %: factor según el tipo de amenaza
  - inundación: cercanía al cauce, `1 − min(distancia, 300) / 300`
  - deslizamiento: pendiente, `min(pendiente, 60) / 60`
  - incendio: cercanía a la vegetación, `1 − min(distancia, 250) / 250`
- 20 %: historial de la zona (eventos y afectación 2015–2026, normalizado frente a la zona con más eventos).

**Vulnerabilidad física (VF)**
- 25 %: material (concreto 0 · mixto 0,5 · bahareque 0,7 · madera 0,8 · materiales recuperados 1,0)
- 25 %: estado estructural (bueno 0 · regular 0,5 · malo 1,0)
- 15 %: ocupación informal
- 15 %: eventos previos en el inmueble, `min(eventos, 4) / 4`
- 10 %: falta de protección (sin alcantarillado en inundación · sin muro de contención en deslizamiento)
- 10 %: construcción nueva sin visita técnica

**Vulnerabilidad social (VS)**
- 40 %: proporción de personas vulnerables (menores de 5, adultos mayores y personas con discapacidad)
- 30 %: grupo SISBÉN del hogar más pobre (A 1,0 · B 0,75 · C 0,4 · D 0,1 · sin encuesta 0,75)
- 15 %: tenencia (posesión sin título 1,0 · arriendo y familiar 0,6 · propia 0,2)
- 15 %: estrato (1 → 1,0 · 2 → 0,6 · 3 → 0,3)

**Exposición (E)**: `0,4 + 0,6 × min(personas, 8) / 8`; vale 0 si no vive nadie o si el inmueble se reubica.

**Niveles** (iniciales, se calibran con la distribución real): crítico ≥ 50 · alto 35–49 · medio 20–34 · bajo < 20.

**Explicación**: para cada inmueble se guarda el aporte de cada variable al puntaje y se muestran las 3 que más lo subieron (por ejemplo: "pendiente 52 %", "estado malo", "2 menores de 5 años").

---

## 5. Plan de prevención por zona

**Reglas de medida** (se aplican por grupo de inmuebles dentro de cada zona; cada decisión guarda la regla que la produjo):

| Medida | Regla | Efecto supuesto en el recálculo |
|---|---|---|
| **Reubicar** | Crítico, en polígono de amenaza alta y no mitigable: pendiente > 45 % o a menos de 30 m del cauce, con estado malo o material precario. La herramienta lo **propone como "pendiente de concepto técnico"**: la declaratoria de riesgo no mitigable la hace la entidad, como en el programa de reasentamiento de Bogotá (IDIGER y Caja de la Vivienda Popular) | Exposición = 0 |
| **Mitigar** (obra colectiva + mejoramiento) | Zona con concentración de inmuebles críticos o altos cuya amenaza se puede reducir: muro y drenaje en ladera, canalización o limpieza de cauce, franja cortafuego | Obra: amenaza × 0,6 (cortafuego × 0,5). Mejoramiento: estado → bueno, material → concreto |
| **Vigilar y controlar la ocupación** | Construcciones nuevas de 2026, inmuebles sin visita técnica o con datos imputados, crecimiento informal | Sin cambio inmediato en el puntaje; se programa la visita técnica |
| **Comunicar a las familias** | Inmuebles medios y bajos en zona de amenaza | Sin cambio en el puntaje; alertas y ficha para la familia |

**Estado de seguimiento por inmueble**: identificado → visitado → en intervención → resuelto (y, para reubicar, "pendiente de concepto técnico"). Evita que el plan se quede en papel, como pasó en casos de familias que siguen expuestas años después de declarado el riesgo. La app de campo (sección 9) actualiza el estado.

**Orden de intervención**: índice de prioridad por zona = suma de puntajes de inmuebles críticos y altos, ponderando ×2 a las personas vulnerables (menores de 5, adultos mayores, discapacidad), más el historial de eventos. Se ordena de mayor a menor.

**Meta de reducción**: se recalcula el puntaje aplicando las medidas y se reporta, por zona y en total, cuántos inmuebles críticos bajan de nivel, cuántas personas y cuántas personas vulnerables.

**Costeo (bonus)**: costo de cada medida con `costos_referencia.csv` (los metros lineales se estiman a partir de la longitud del cauce o del frente de ladera de la zona; los supuestos quedan documentados), costo por persona protegida y comparación mitigar vs. reubicar por grupo.

---

## 6. Privacidad (Ley 1581 de 2012)

- **Roles**: administrador, analista de riesgo y técnico de campo (con usuario y clave); ciudadano (sin inicio de sesión).
- **Vista ciudadana**: datos agregados por zona o barrio y búsqueda por dirección que muestra solo nivel, tipo de amenaza y recomendaciones, con límite de consultas y bitácora (riesgo de privacidad aceptado por el equipo).
- **Ocultar conteos pequeños**: en la vista ciudadana, cualquier conteo menor a 5 se muestra como "menos de 5", para que nadie identifique hogares en barrios pequeños.
- **Aviso de privacidad**: visible en la vista ciudadana y aceptado por cada usuario al primer inicio de sesión; indica responsable, finalidad, datos tratados y cómo consultar, corregir o pedir la supresión de datos (Ley 1581).
- **Cifrado**:
  - en tránsito: HTTPS en todos los servicios de Railway;
  - en reposo: columnas sensibles de hogares cifradas en la base de datos (`DATA_ENCRYPTION_KEY`) y claves de usuario con hash (Argon2 o bcrypt);
  - en la app de campo: almacenamiento local cifrado, para que el robo del equipo no exponga las visitas.
- Los datos de hogares se mantienen en una tabla separada y solo se exponen por endpoints del analista y el administrador.
- Los mensajes dirigidos a un hogar usan solo `acepta_notificaciones = True` y teléfonos enmascarados; las alertas por zona no tienen esa restricción.
- **Al servidor QVAC de la organización nunca se envían datos de hogares**; solo atributos físicos de inmuebles y datos agregados (detalle en la sección 9).

---

## 7. Entregables

1. Prototipo funcional desplegado en Railway (URL) e instrucciones para ejecutarlo en local.
2. Modelo de clasificación documentado + `resultados_riesgo.csv`.
3. Plan de prevención por zona con meta de reducción.
4. Documento de integración (≤ 3 páginas): catastro, SISBÉN, POT y sistemas de emergencias; GeoJSON y API REST con metadatos mínimos por capa (fuente, fecha, licencia, nivel de agregación); actualización de datos; canales de notificación; protección de datos. Se presenta como el **componente municipal del sistema de información de gestión del riesgo que pide la Ley 1523 (art. 45)**, capaz de alimentar por API la plataforma nacional SNIGRD.
5. Pitch de 5 minutos con demo en vivo. Usa los antecedentes de `docs/antecedentes.md`: no es "otra app", es la pieza de planeación preventiva que falta entre las obras (canalización) y las alertas (IDEAM, SIATA).

Para el reto QVAC se suman los entregables de la sección 9.

## 8. Orden de construcción

> La división de trabajo y el plan de los dos días se definen con el equipo (pendiente).

1. Limpieza de datos y reporte.
2. Modelo de riesgo: componentes, estimación de w1 y w2, validación y explicación por inmueble.
3. Base de datos, API y mapa (zonas, cauces, inmuebles, eventos).
4. Lista priorizada, filtros, ficha y matriz de riesgo.
5. Plan por zona, indicadores y meta de reducción.
6. Roles, aviso de privacidad, cifrado y vista ciudadana con conteos pequeños ocultos.
7. Despliegue en Railway: un servicio web (backend y frontend) y la base de datos.
8. Capa QVAC: Atlas, el asistente del analista con tool calls → ficha familiar en lenguaje sencillo.
9. Bonus: costeo → alerta por lluvia → notificaciones simuladas.
10. Capa Pears: app de campo sin conexión → sincronización P2P → distribución por `pear://` → datos compartidos entre entidades.

---

## 9. Capa de IA y P2P (reto QVAC by Tether)

### Reglas del reto que condicionan el diseño
- **Toda la inferencia de IA corre con QVAC.** Usamos el **servidor QVAC de la organización**, que el reto ofrece a los equipos (Qwen, API compatible con OpenAI en `/v1/chat/completions`, con tool calls). El equipo ya tiene la API key.
- **Cero APIs de IA en la nube** (OpenAI, Anthropic, OpenRouter…): enrutar inferencia a una nube cerrada descalifica. Railway solo aloja la aplicación, no hace inferencia. Las APIs de *datos* (por ejemplo Open-Meteo) sí se permiten.
- Entrega: repositorio abierto, diagrama de la ruta de datos e inferencia, pasos de instalación y demo en vivo.

### Principio de diseño
**La IA explica y consulta; no decide el riesgo.** El puntaje, el nivel y el plan salen de la ecuación y las reglas de las secciones 4 y 5. El modelo de lenguaje solo traduce esos resultados a lenguaje natural y responde preguntas llamando a la API.

### Funcionalidades
1. **Atlas, el asistente del analista (QVAC + tool calls)**. Chat en el que el analista pregunta, por ejemplo: "¿Qué zonas atiendo primero y por qué?", "¿Cuántos menores de 5 años quedan en riesgo crítico en ZD-02?" o "¿Qué sale más barato en ZI-04, mitigar o reubicar?". El modelo llama a herramientas que envuelven la API:
   - `ranking_zonas(tipo_amenaza?, localidad?)`
   - `plan_zona(id_zona)`
   - `explicar_inmueble(id_inmueble)` (solo atributos físicos y puntaje; nunca datos de hogares)
   - `meta_reduccion(id_zona?)`
   - `costeo(id_zona, medida)`
   - `alertas_lluvia(fecha?)`

   Cada respuesta muestra las herramientas llamadas y los datos que devolvieron, para que el analista pueda verificarla.
2. **Ficha para la familia en lenguaje sencillo (QVAC)**. A partir del desglose del puntaje, el modelo redacta "tu nivel de riesgo, por qué y qué hacer". La plantilla fija el contenido mínimo (nivel, 3 causas, 3 acciones, a quién llamar: línea 123 y línea 195 del Distrito) y un validador comprueba que el nivel y las causas coincidan con el modelo. La base son recomendaciones fijas por tipo de amenaza y nivel (al estilo de ThinkHazard!), que el modelo personaliza.
3. **Mensajes de alerta por zona (QVAC)**. Redacción del mensaje simulado (SMS/WhatsApp) cuando la lluvia supera el umbral, adaptado al tipo de amenaza y al canal preferido.

   **Guía de tono** para la ficha y las alertas, tomada de CrisiText: qué pasa, qué hacer, cuándo y a quién llamar; frases cortas, sin tecnicismos, tono de "vecino que sabe". Algunos ejemplos de CrisiText sirven para evaluar las respuestas del modelo.
4. **Visitas de campo sin conexión con sincronización P2P (Pears)**. App de campo de escritorio (Pear runtime, con Hypercore/Hyperbee para el registro de visitas y Autobase para combinar escritores) en la que el técnico de campo:
   - descarga la lista de inmuebles a visitar en su zona (prioridad: construcciones nuevas de 2026 sin visita, datos imputados, críticos);
   - registra la visita sin internet con un **formulario corto al estilo ODK/KoboToolbox**: pocos campos, listas cerradas (material, estado estructural, ocupación), coordenadas, foto opcional, observaciones y nuevo estado de seguimiento, con validación en el momento;
   - guarda las visitas en almacenamiento local cifrado;
   - sincroniza entre pares con los demás técnicos y con el equipo central al recuperar conexión.

   Al sincronizar, el puntaje del inmueble se recalcula con los datos de la visita. A diferencia de KoboToolbox y ODK, que sincronizan siempre contra un servidor central, aquí la sincronización es entre pares.
5. **Distribución de la app de campo por `pear://`**. La app se instala y actualiza desde un enlace P2P, sin tienda de aplicaciones ni servidor de descargas.
6. **Datos compartidos entre entidades (Hyperdrive)**. Las capas GeoJSON y el plan vigente se publican en un Hyperdrive de solo lectura que Defensa Civil, Bomberos u otras dependencias replican entre pares, sin servidor central.

### Ruta de datos e inferencia
```
[Datos del sample] → pipeline Python (limpieza, modelo, plan) → PostgreSQL + PostGIS  ┐
                                                                                        │ Railway (red privada)
   Navegador ◄── HTTPS ──► Servicio web FastAPI (frontend Leaflet + API REST/GeoJSON, roles) ◄┘
                                         │                    ▲
                    tool calls (HTTPS)   │                    │ visitas sincronizadas
                                         ▼                    │
                         Servidor QVAC de la organización     App de campo Pear (offline, cifrada)
                         (Qwen, sin datos de hogares)         ◄─P2P─► otros técnicos
                                                              Hyperdrive de capas ◄─P2P─► otras entidades
```

### Privacidad en la capa de IA
- **Al servidor QVAC de la organización nunca se envían datos de hogares** (composición, SISBÉN, tenencia, teléfonos). Las herramientas solo devuelven atributos físicos de inmuebles, puntajes y datos agregados.
- El asistente solo está disponible para el analista y el administrador.
- Los registros de visitas P2P viajan cifrados entre pares autorizados (claves de Hypercore compartidas solo con los técnicos).

### Configuración y secretos
- La API key del servidor QVAC va en un archivo `.env` local y en las variables de entorno de Railway, **nunca en el repositorio**. Se incluyen `.env.example` sin valores y `.env` en `.gitignore` (ya creados).
- La URL y el modelo del servidor de inferencia son configurables (`QVAC_BASE_URL`, `QVAC_MODEL`).

### Entregables adicionales (reto QVAC)
- Diagrama de la ruta de datos e inferencia (el de arriba, ampliado en `docs/`).
- Pasos de instalación: backend, frontend, base de datos, variables de entorno y runtime de Pear.
- Demo en vivo: el asistente respondiendo con QVAC y dos equipos sincronizando una visita sin internet. En el pitch se explica que la inferencia corre en el servidor QVAC de la organización, opción prevista por el reto.

### Modelos de QVAC
- **En el servidor de la organización** (el que usaremos): el modelo es **`qwen4-mtp`** (servido con llama.cpp), el único que lista `/v1/models`; el documento del reto lo describe como Qwen3.8-27B-Q4_K_M. Prueba del 9 de diciembre de 2026: la conexión valida el certificado sin configuración extra y una llamada con una herramienta (`plan_zona`) devolvió la llamada correcta en unos 3 segundos. La respuesta trae un campo `reasoning_content` con el razonamiento interno del modelo, que no se muestra al usuario. El nombre `swift-1.5` de los ejemplos del documento no existe en el servidor.
- **Qué más ofrece QVAC** (solo con la SDK en un equipo propio, por eso queda como trabajo futuro): modelos de texto en formato GGUF (ejemplos de su documentación: Llama 3.2 1B/3B, Qwen3 1.7B y 4B), embeddings (GTE Large) para búsqueda semántica, voz a texto (Whisper, Parakeet), texto a voz, traducción (Bergamot) y OCR.

### Cómo puntúa en cada reto
| Pieza | Territorios Inteligentes | QVAC by Tether |
|---|---|---|
| Modelo estadístico y plan explicables | Calidad técnica, impacto, plan | Problema e impacto |
| Atlas (asistente con tool calls) | Facilidad de uso para funcionarios | Implementación de QVAC, diseño |
| Ficha familiar en lenguaje sencillo | Bonus (ficha para la familia) | Implementación de QVAC, diseño |
| Visitas de campo P2P, `pear://` y Hyperdrive | Bonus (registro de visitas) | Implementación de Pears |
| Despliegue en Railway | Viabilidad (bajo costo, URL pública) | Arquitectura técnica |
| Avisos, cifrado y conteos ocultos | Privacidad (Ley 1581) | Diseño y experiencia |

---

## 10. Integración con los servicios digitales de la Alcaldía

Lo que existe hoy (búsqueda del 9 de diciembre de 2026; fuentes en `docs/referencias.md`):

| Servicio | Qué es | Cómo nos conectamos |
|---|---|---|
| Sede electrónica `barranquilla.gov.co` | Portal oficial con el Manual de Servicios y Trámites | Enlace desde la vista ciudadana y la ficha; misma identidad visual básica (colores y lenguaje) |
| Portal de Trámites y Servicios (febrero 2026) | Trámites en línea; arrancó con Tránsito | Propuesta: publicar "Consulta tu riesgo" como un servicio más del portal |
| Ventanilla Única Virtual (PQRSD) | Peticiones, quejas, reclamos y solicitudes | Enlace para que el ciudadano reporte un riesgo o pida corregir sus datos (derechos de la Ley 1581) |
| Línea 195, WhatsApp y Telegram del Distrito | Canales de atención | En la ficha y en las alertas como canales de contacto |
| Línea 123 | Emergencias; avisa a la Oficina de Gestión del Riesgo | En la ficha y las alertas: "en emergencia, llama al 123" |
| Datos abiertos (`datos.gov.co` y sitio de la Alcaldía; plan de apertura 2026–2027) | Incluye el mapa de barrios según el POT | Cargar los límites de barrios del POT por la API de datos.gov.co para validar los nombres de barrio y agregar la vista ciudadana |
| UBIBAQ (visor catastral) y datos abiertos de catastro (CC BY-SA 4.0) | Consulta por referencia catastral o dirección | Trabajo futuro: cruzar `codigo_predial` con catastro real |
| Oficina de Gestión del Riesgo: plan de laderas, planes comunitarios, informes de gestión | Documentos de planeación | Fuente para las recomendaciones de la ficha; trabajo futuro: búsqueda semántica sobre ellos |

No encontramos un canal oficial de alertas por WhatsApp de la Oficina de Gestión del Riesgo, ni el estado del "observatorio virtual" que menciona su informe de 2023. Conviene preguntarlo en la mentoría.

---

## 11. Trabajo futuro y pendientes

**Trabajo futuro** (decidido el 9 de diciembre de 2026):
- **Documento de integración** detallado con catastro, SISBÉN, POT y emergencias. **Ojo: es el entregable 4 obligatorio del reto Territorios**; aunque su desarrollo técnico sea futuro, hay que entregar el documento de máximo 3 páginas.
- Tabla de costos de operación, manual del funcionario y escalamiento a toda la ciudad.
- Demostración de ejecución en hardware local (SDK de QVAC y Holesail).
- Historia de la zona protagonista para el pitch.
- Capacidades extra de QVAC con la SDK: consulta por voz, búsqueda semántica en documentos de la Oficina de Gestión del Riesgo.
- Cruce con catastro real (UBIBAQ).

**Pendientes**:
- División de trabajo y plan de los dos días (lo define el equipo).
- Diseño de la interfaz: pantallas por definir.
- Crear el repositorio público cuando el equipo lo indique (`.gitignore` y `.env.example` ya están listos).
- Confirmar con la organización que el proyecto se puede presentar a los dos retos (el equipo confirmó que sí).
- ~~Probar el servidor QVAC~~ Hecho el 9 de diciembre de 2026: modelo `qwen4-mtp` y tool calls funcionando con una herramienta. Falta probar el asistente completo con varias preguntas y herramientas.
