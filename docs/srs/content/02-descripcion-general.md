# Descripción general {#sec:general}

## Perspectiva del producto

Hoy la información para decidir dónde intervenir está dispersa: fichas de visita, bases de predios, reportes de eventos y mapas de amenaza en formatos distintos. En Barranquilla el esfuerzo se ha centrado en obras de canalización de arroyos y en alertas durante la lluvia; falta una herramienta para la etapa **anterior**: saber qué viviendas y familias siguen expuestas, en qué orden intervenir y con qué medida.

Datos y territorio es esa pieza de planeación preventiva. Se propone como el componente municipal del sistema de información de gestión del riesgo que pide la Ley 1523 [@ley1523], capaz de alimentar por API la plataforma nacional SNIGRD (@IR-001, @IR-002). También se conecta con los servicios digitales del Distrito: enlaza la línea 123, la línea 195, la Ventanilla Única Virtual y la sede electrónica (@IR-007), y usa los barrios del POT publicados como datos abiertos (@IR-006).

## Funciones del producto

En términos generales, el producto debe:

- cargar y limpiar los datos del sample (@FR-001 a @FR-008);
- calcular y explicar un puntaje y un nivel de riesgo por inmueble (@FR-009 a @FR-014);
- mostrar el mapa, la lista priorizada y la ficha de cada inmueble (@FR-015 a @FR-018);
- generar el plan de prevención por zona con su meta de reducción (@FR-019 a @FR-025);
- ofrecer funciones adicionales: costeo, alertas por lluvia, notificaciones simuladas y ficha familiar (@FR-026 a @FR-030);
- controlar el acceso por roles y ofrecer una vista ciudadana (@FR-031 a @FR-037);
- asistir al analista con IA local (@FR-038 a @FR-041);
- registrar visitas de campo sin conexión, sincronizarlas entre pares y distribuir la app por enlace P2P (@FR-042 a @FR-045, @FR-048, @FR-049).

## Clases de usuario {#sec:usuarios}

| Rol | Acceso | Qué hace | Datos que ve |
|:----|:-------|:---------|:-------------|
| Administrador | Usuario y clave | Gestiona usuarios y roles, carga datos, ajusta pesos y umbrales, revisa la bitácora | Todo |
| Analista de riesgo | Usuario y clave | Planea la prevención: mapa, lista, plan, indicadores, asistente de IA Atlas | Inmuebles, puntajes, plan y datos agregados de hogares |
| Técnico de campo | Usuario y clave | Registra visitas sin conexión y actualiza el estado de seguimiento | Su lista de visitas y los datos físicos de esos inmuebles; no ve datos de hogares |
| Ciudadano | Sin inicio de sesión | Consulta el riesgo de su zona o barrio y busca su dirección | Datos agregados por zona o barrio; para una dirección, solo nivel, tipo de amenaza y recomendaciones |

Table: Roles de Datos y territorio. {#tbl:roles}

## Entorno de operación

- **Despliegue:** Railway, con dos servicios: un servicio web en el que FastAPI sirve el frontend y la API desde el mismo dominio con HTTPS, y la base de datos PostgreSQL con PostGIS, accesible solo desde la red privada de Railway (@CR-001, @NFR-017).
- **IA:** servidor QVAC de la organización del reto (modelo `qwen4-mtp`, descrito en el documento del reto como Qwen3.8-27B-Q4_K_M), al que nunca se envían datos de hogares (@CR-002, @NFR-010).
- **App de campo:** aplicación de escritorio con el runtime de Pear, para laptop o tablet, distribuida por enlace `pear://` (@FR-048).
- **Clientes:** navegadores de escritorio actuales para el analista y el administrador; navegadores de escritorio y móviles para el ciudadano.

## Restricciones de diseño e implementación

- Toda inferencia de IA debe hacerse con QVAC; está prohibido usar APIs de IA en la nube (@NFR-009).
- La IA explica y consulta, pero **no decide el riesgo**: el puntaje, el nivel y el plan salen de la fórmula y las reglas publicadas (@NFR-014).
- Solo se usan el sample sintético y datos abiertos citados (@CR-004).
- El repositorio es público, por lo que ningún secreto puede quedar versionado (@CR-005).
- El plazo de construcción es de dos días.

## Supuestos y dependencias

- El servidor QVAC de la organización está disponible durante los dos días y responde llamadas con herramientas de forma fiable; el equipo ya tiene la API key.
- La organización permite presentar el mismo proyecto a los dos retos.
- Los pesos del modelo y los umbrales de nivel se validan con el experto en gestión del riesgo en la mentoría 1.
- La API de Open-Meteo está disponible durante la demo; si no, la alerta usa solo los datos de septiembre de 2026 del sample.

## Riesgos del proyecto {#sec:riesgos}

| Riesgo | Efecto | Mitigación |
|:-------|:-------|:-----------|
| La consulta ciudadana por dirección expone el nivel de riesgo de inmuebles de terceros | Puede restar en el criterio de privacidad (10 %) | Solo nivel, tipo de amenaza y recomendaciones (@NFR-006); límite de consultas y bitácora (@NFR-007, @FR-037); decisión explícita del equipo |
| El servidor QVAC compartido se satura o falla en la demo | El asistente no responde | Indicador de progreso, mensaje de servicio no disponible (@IR-003) y video de respaldo de la demo |
| Las llamadas con herramientas del modelo son poco fiables | Respuestas erradas del asistente | Prueba inicial superada el 9 de diciembre de 2026 (una herramienta); probar el asistente completo el día 1 y, si falla, el código elige la herramienta y el modelo solo redacta |
| Pears es una tecnología nueva para el equipo | Retrasos en el día 2 | Prueba temprana el día 1; prioridad *Debería* para la app de campo |
| w2 estimado sale cercano a 0 | El modelo ignora la población vulnerable | Piso normativo de 0,3 documentado (@FR-046) y análisis de sensibilidad (@FR-047) |
| Datos personales en un servicio en la nube (Railway) | Exposición ante una brecha | Cifrado en tránsito y en reposo (@NFR-017, @NFR-018), roles y bitácora |

Table: Riesgos del proyecto y su mitigación. {#tbl:riesgos}

## Trabajo futuro {#sec:futuro}

Quedan fuera de esta versión, por decisión del equipo del 9 de diciembre de 2026:

- Integración técnica detallada con catastro (UBIBAQ), SISBÉN, POT y sistemas de emergencias. El **documento de integración** de máximo 3 páginas sí se entrega, porque es obligatorio en el reto Territorios.
- Tabla de costos de operación, manual del funcionario y escalamiento a toda la ciudad.
- Ejecución de la IA en hardware propio con la SDK de QVAC y acceso remoto con Holesail (@IR-004).
- Capacidades adicionales de QVAC: consulta por voz (voz a texto y texto a voz) y búsqueda semántica sobre los documentos de la Oficina de Gestión del Riesgo.
- Historia de una zona protagonista para el pitch.

**Por definir:** el diseño de las pantallas y la división de trabajo del equipo.
