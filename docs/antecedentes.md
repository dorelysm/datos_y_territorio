# Antecedentes: sistemas similares

Búsqueda realizada el 9 de diciembre de 2026. Sirve para la documentación y el pitch: qué existe, qué le falta y en qué se diferencia "Datos y territorio".

## 1. Barranquilla

| Antecedente | Qué hace | Qué le falta frente a nuestro reto |
|---|---|---|
| Prototipos académicos de alerta temprana de arroyos (Universidad de la Costa 2014; app web con sensores y semáforo 2017; red de sensores Waspmote/XBee) | Alertan a ciudadanos sobre el nivel de peligro de los arroyos | Son alertas en tiempo real, no planeación preventiva por inmueble; quedaron como prototipos |
| Modelo de alerta temprana comunitario (U. Distrital, 2024) | Detecta desbordamientos de arroyos en redes sociales con PLN y aprendizaje automático | Reacciona al evento; no prioriza viviendas ni propone medidas |
| Canalización de arroyos (Distrito / ADI) | Obra de mitigación: más de 67–70 km canalizados; varios arroyos aún pendientes, con críticas por nuevos puntos de riesgo | Es la medida "mitigar" a gran escala; no hay una herramienta pública que muestre qué viviendas siguen expuestas |
| Alertas IDEAM / CRA (2026) | Alertas amarillas por formación de arroyos en Barranquilla y Soledad | Alertas por región, no por zona ni por hogar |

**Lección**: en Barranquilla el esfuerzo se ha centrado en las obras y en alertar durante la lluvia. El vacío está **antes**: saber qué viviendas y familias siguen expuestas, en qué orden intervenir y qué medida aplicar.

## 2. Colombia

| Antecedente | Qué hace | Lección para nosotros |
|---|---|---|
| **SIATA** (Medellín y Valle de Aburrá, desde 2005) | Alertas por inundación, deslizamiento, incendio, rayos y calidad del aire; unas 1.200 estaciones; sirenas operadas con la comunidad; reconocido por la ONU (EW4All) | Referente en monitoreo y comunicación con la comunidad. Su fuerza es la instrumentación costosa; nosotros apostamos por la planeación con datos existentes, a bajo costo |
| **SIRE / IDIGER** (Bogotá) | Sistema de información de riesgo y cambio climático, interoperable con la UNGRD, para instituciones y ciudadanía | Confirma que la interoperabilidad (estándares, API) es lo que piden las entidades |
| **Reasentamiento IDIGER + Caja de la Vivienda Popular** (Bogotá) | IDIGER declara "alto riesgo no mitigable" y la CVP reubica a las familias (decreto 330 de 2020, resolución 1139 de 2022); unos 6.000 predios identificados; casos de familias aún expuestas pese a órdenes judiciales | Valida nuestra regla "reubicar solo si no es mitigable", y muestra el cuello de botella: priorizar entre miles de predios con recursos limitados |
| **SNIGRD** (UNGRD con MinTIC, 2026) | Plataforma nacional pública con emergencias, amenazas, inversión y capacidades (Ley 1523, art. 45) | Nuestro sistema puede ser el componente municipal que la ley pide y alimentar al SNIGRD por API |
| **Índice Municipal de Riesgo** (DNP) | Riesgo agregado por municipio, ajustado por capacidades | Escala municipal; nosotros bajamos al inmueble |

## 3. Internacional

| Antecedente | Qué hace | Lección para nosotros |
|---|---|---|
| **InaSAFE** (Indonesia y Australia, complemento de QGIS, código abierto) | Cruza una capa de amenaza con una de exposición (edificios, población) y cuenta los afectados por tipo | El mismo enfoque amenaza × exposición; pero exige QGIS y un especialista SIG, y no genera un plan |
| **GeoNode** (GFDRR / Banco Mundial) | Catálogo abierto de datos geoespaciales de riesgo, usado en más de 24 países | Formatos abiertos (GeoJSON, OGC) para interoperar; evolución natural para publicar nuestras capas |
| **ThinkHazard!** (GFDRR) | Amenazas por país o región con recomendaciones de reducción, pensado para no especialistas | Las recomendaciones automáticas para no especialistas funcionan; nosotros las hacemos por zona e inmueble |
| **ReMapLima / cLIMA sin Riesgo** (UCL, Lima) | Mapeo participativo del riesgo cotidiano en asentamientos informales, con drones y la comunidad; usado para focalizar ayuda en COVID-19 | Los riesgos pequeños y frecuentes no aparecen en los registros oficiales; el registro de campo y la participación comunitaria cierran ese vacío |
| **KoboToolbox / ODK** | Encuestas de campo sin conexión que se sincronizan con un servidor al volver la red | Estándar del sector, pero la sincronización va dispositivo → servidor central; no hay sincronización madura entre pares. Ahí entra Pears |

## 4. IA para comunicar el riesgo

| Antecedente | Qué muestra |
|---|---|
| UIT / EW4All | Las alertas deben llegar a toda la población con indicaciones claras y fáciles de usar |
| Asistente de inundaciones con GPT-4 (2024) | Un modelo de lenguaje puede traducir mapas de inundación y vulnerabilidad social en consejos accionables |
| CrisiText (2025) | Más de 400.000 mensajes de alerta con guía de tono de expertos, útiles para evaluar o ajustar un modelo local |
| Evaluación de modelos multimodales para asistencia en desastres (2026) | Advierte vacíos de accesibilidad (personas que no pueden usar texto) |

**Vacío encontrado**: no hallamos evaluaciones de asistentes de alerta **100 % locales** (sin nube). Es un espacio poco explorado, coherente con el reto QVAC.

## 5. En qué se diferencia "Datos y territorio"

1. **Prevención antes del evento, por inmueble**: la mayoría de antecedentes son alertas en tiempo real (SIATA, prototipos de arroyos) o análisis agregados (DNP, ThinkHazard!).
2. **Del puntaje al plan**: InaSAFE cuenta afectados; nosotros asignamos una medida, un orden y una meta de reducción con reglas explicables.
3. **Bajo costo y datos existentes**: no requiere red de sensores ni especialistas SIG; funciona con bases de predios, fichas de visita y eventos.
4. **Visitas de campo sin conexión con sincronización entre pares**: resuelve la limitación de KoboToolbox y ODK (dependen de un servidor central).
5. **IA local para explicar el riesgo**: lenguaje sencillo para familias y funcionarios sin enviar datos personales a la nube (Ley 1581).
6. **Encaja en el marco legal**: componente municipal del sistema de información que pide la Ley 1523 (art. 45), interoperable con el SNIGRD.

## Fuentes

Todas las fuentes están en [referencias.md](referencias.md).
