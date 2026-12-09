# Plan de trabajo

Este plan reúne todo lo necesario para terminar "Datos y territorio" en los dos retos: Hackatón Territorios Inteligentes ("Territorio Previene") y QVAC by Tether. Las fases van en orden de dependencia y no tienen fechas; los responsables los asigna el equipo.

**Leyenda.** Prioridad según el SRS: Debe (must), Debería (should), Podría (could). La prioridad de cada tarea es la más alta de sus requisitos. Estado: `[ ]` pendiente, `[x]` hecha.

## Resumen

| Fase | Objetivo | Tareas | Estado |
|---|---|---|---|
| F0 Preparación | Tener idea, SRS, antecedentes, prueba de QVAC y datos limpios | 4 | 4/4 hechas |
| F1 Modelo de riesgo | Calcular, validar y documentar el puntaje explicable por inmueble | 10 | 0/10 hechas |
| F2 Plan de prevención | Asignar medidas, orden, meta de reducción y costeo | 8 | 0/8 hechas |
| F3 Base de datos y API | Guardar datos, exponer la API y controlar el acceso por rol | 13 | 13/13 hechas |
| F4 Interfaz web | Mapa, listas, fichas, vista ciudadana y accesibilidad | 11 | 0/11 hechas |
| F5 Despliegue | Publicar en Railway con HTTPS y secretos fuera del repositorio | 4 | 0/4 hechas |
| F6 IA con QVAC (Atlas) | Asistente con herramientas, ficha familiar y pruebas | 7 | 1/7 hechas |
| F7 Bonus Territorios | Alerta por lluvia, notificaciones, ficha imprimible y datos externos | 6 | 0/6 hechas |
| F8 App de campo con Pears | Visitas sin conexión, sincronización P2P y distribución | 7 | 1/7 hechas |
| F9 Entregables y cierre | README, diagramas, documento de integración, pitch y repositorio | 7 | 1/7 hechas |
| **Total** | | **77** | **18/77 hechas** |

## F0 Preparación

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-01 | Definir la idea, el alcance y la arquitectura (`idea.md`) | BR-001 a BR-009, CR-003 | Debe | Ninguna | por asignar | [x] |
| T-02 | Redactar el SRS v0.2 (PDF) y reunir antecedentes y referencias | Documento SRS (sin ID); `docs/antecedentes.md`, `docs/referencias.md` | Debe | T-01 | por asignar | [x] |
| T-03 | Probar el servidor QVAC (modelo `qwen4-mtp` y tool calls) | CR-002, IR-003 (parcial) | Debe | Ninguna | por asignar | [x] |
| T-04 | Limpiar los datos y generar el reporte de limpieza (`pipeline/limpieza.py`, 25 pruebas) | FR-001 a FR-008, TC-001 | Debe | T-01 | por asignar | [x] |

## F1 Modelo de riesgo

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-05 | Calcular los componentes A, VF, VS y E | FR-009 | Debe | T-04 | por asignar | [ ] |
| T-06 | Estimar w1 y w2 con regresión de Poisson no negativa y piso de 0,3 para w2 | FR-046 | Debe | T-05 | por asignar | [ ] |
| T-07 | Calcular el puntaje de 0 a 100 y el nivel por umbrales | FR-010, FR-011, NFR-014 | Debe | T-05, T-06 | por asignar | [ ] |
| T-08 | Calcular la explicación por inmueble (las 3 variables que más suben el puntaje) | FR-012 | Debe | T-07 | por asignar | [ ] |
| T-09 | Construir la matriz amenaza por vulnerabilidad (3x3) | FR-013 | Debería | T-07 | por asignar | [ ] |
| T-10 | Validar el modelo y analizar la sensibilidad a w1 | FR-047 | Debería | T-06, T-07 | por asignar | [ ] |
| T-11 | Generar `resultados_riesgo.csv` | FR-014, DR-001 | Debe | T-07, T-08 | por asignar | [ ] |
| T-12 | Probar el modelo con casos calculados a mano | TC-002 | Debe | T-11 | por asignar | [ ] |
| T-13 | Documentar el modelo en `docs/modelo.md` | FR-009 a FR-014 (documentación) | Debe | T-10, T-12 | por asignar | [ ] |
| T-14 | Validar pesos y umbrales con el experto en la mentoría 1 | FR-047 (validación externa) | Debería | T-10 | por asignar | [ ] |

## F2 Plan de prevención

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-15 | Asignar la medida por reglas a cada grupo de inmuebles | FR-019 | Debe | T-11 | por asignar | [ ] |
| T-16 | Marcar la reubicación como pendiente de concepto técnico | FR-020 | Debe | T-15 | por asignar | [ ] |
| T-17 | Ordenar la intervención por zona | FR-021 | Debe | T-11 | por asignar | [ ] |
| T-18 | Calcular la meta de reducción (antes y después del plan) | FR-022 | Debe | T-15 | por asignar | [ ] |
| T-19 | Calcular los indicadores de población vulnerable | FR-023 | Debe | T-18 | por asignar | [ ] |
| T-20 | Generar `plan_prevencion.csv` | FR-025, DR-002 | Debe | T-16, T-17, T-18, T-19 | por asignar | [ ] |
| T-21 | Probar el plan | TC-004 | Debe | T-20 | por asignar | [ ] |
| T-22 | Costear las medidas y comparar mitigar frente a reubicar (`costos_referencia.csv`) | FR-026 | Debería | T-20 | por asignar | [ ] |

## F3 Base de datos y API

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-23 | Crear el esquema en PostgreSQL + PostGIS, con los datos de hogares en tabla aparte, y cargar los datos limpios | DR-003 | Debe | T-20 | por asignar | [x] |
| T-24 | Cifrar las columnas sensibles de hogares y guardar las claves de usuario con hash | NFR-018, NFR-004 | Debe | T-23 | por asignar | [x] |
| T-25 | Implementar la API REST con FastAPI y su documentación OpenAPI | IR-001 | Debe | T-23 | por asignar | [x] |
| T-26 | Publicar las capas GeoJSON con metadatos mínimos (fuente, fecha, licencia, nivel de agregación) | IR-002 | Debe | T-25 | por asignar | [x] |
| T-27 | Implementar el inicio de sesión por rol y el control de acceso en la API | FR-031, NFR-005 | Debe | T-24, T-25 | por asignar | [x] |
| T-28 | Implementar la gestión de usuarios y roles | FR-034 | Debe | T-27 | por asignar | [x] |
| T-29 | Registrar la bitácora de accesos y definir su retención | FR-037, DR-005 | Debería | T-27 | por asignar | [x] |
| T-30 | Ocultar los conteos menores de 5 y minimizar los datos en las vistas públicas | NFR-015, NFR-006 | Debe | T-25 | por asignar | [x] |
| T-31 | Implementar la consulta ciudadana por dirección, con límite de consultas | FR-033, NFR-007 | Debería | T-29, T-30 | por asignar | [x] |
| T-32 | Registrar el estado de seguimiento por inmueble | FR-024 | Debería | T-23, T-27 | por asignar | [x] |
| T-33 | Implementar la carga y actualización de datos | FR-035 | Debería | T-04, T-23 | por asignar | [x] |
| T-34 | Permitir el ajuste de pesos y umbrales | FR-036 | Debería | T-07, T-27 | por asignar | [x] |
| T-35 | Ejecutar las pruebas TC-006 y TC-011 | TC-006, TC-011 | Debe | T-24, T-27, T-30 | por asignar | [x] |

## F4 Interfaz web

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-36 | Diseñar las pantallas de la interfaz (pendiente en `idea.md` §11) | NFR-011, NFR-012 | Debería | T-25 | por asignar | [ ] |
| T-37 | Mostrar el mapa de amenaza e inmuebles (Leaflet y OpenStreetMap) | FR-015 | Debe | T-26, T-36 | por asignar | [ ] |
| T-38 | Mostrar la capa de eventos históricos y el calor por zona | FR-016 | Debería | T-37 | por asignar | [ ] |
| T-39 | Mostrar la lista priorizada con filtros por localidad, barrio, zona y tipo de amenaza | FR-017 | Debe | T-25, T-36 | por asignar | [ ] |
| T-40 | Mostrar la ficha del inmueble | FR-018 | Debe | T-25, T-36 | por asignar | [ ] |
| T-41 | Mostrar la vista de plan e indicadores | FR-021 a FR-023 | Debe | T-20, T-36 | por asignar | [ ] |
| T-42 | Crear la vista ciudadana sin inicio de sesión, con aviso de privacidad | FR-032, NFR-016 | Debe | T-30, T-36 | por asignar | [ ] |
| T-43 | Agregar enlaces a los canales oficiales del Distrito | IR-007 | Debería | T-42 | por asignar | [ ] |
| T-44 | Revisar la accesibilidad visual y el uso sin capacitación | NFR-011, NFR-012 | Debería | T-37, T-39, T-40, T-42 | por asignar | [ ] |
| T-45 | Medir el tiempo de respuesta de las vistas y del procesamiento completo | NFR-001, NFR-002 | Debe | T-37, T-39 | por asignar | [ ] |
| T-46 | Ejecutar las pruebas de interfaz (TC-003) y de usabilidad (TC-010) | TC-003, TC-010 | Debería | T-44, T-45 | por asignar | [ ] |

## F5 Despliegue

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-47 | Desplegar en Railway el servicio web (FastAPI sirve frontend y API) y la base de datos, con HTTPS | CR-001, NFR-017 | Debe | T-46 | por asignar | [ ] |
| T-48 | Configurar las variables de entorno y los secretos fuera del repositorio | CR-005, NFR-004 | Debe | T-47 | por asignar | [ ] |
| T-49 | Ejecutar la prueba de rendimiento | TC-009 | Debe | T-47 | por asignar | [ ] |
| T-50 | Ejecutar la revisión de arquitectura | TC-012 | Debe | T-48 | por asignar | [ ] |

## F6 IA con QVAC (Atlas)

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-51 | Crear el cliente QVAC configurable (`QVAC_BASE_URL`, `QVAC_MODEL`) con manejo de caída del servicio | IR-003, NFR-009 | Debe | T-03, T-25 | por asignar | [ ] |
| T-52 | Implementar las herramientas de tool calls: `ranking_zonas`, `plan_zona`, `explicar_inmueble`, `meta_reduccion`, `costeo` y `alertas_lluvia` | FR-038 | Debe | T-20, T-51 | por asignar | [ ] |
| T-53 | Mostrar en cada respuesta las herramientas llamadas y los datos que devolvieron | FR-039 | Debe | T-52 | por asignar | [ ] |
| T-54 | Garantizar que no viajan datos de hogares al servidor QVAC | NFR-010 | Debe | T-52 | por asignar | [ ] |
| T-55 | Redactar la ficha familiar en lenguaje sencillo, con validador de nivel y causas | FR-040 | Debería | T-08, T-52 | por asignar | [ ] |
| T-56 | Redactar los mensajes de alerta de forma local | FR-041 | Podría | T-51 | por asignar | [ ] |
| T-57 | Probar el asistente con 10 preguntas y medir el tiempo de respuesta | NFR-003, TC-007 | Debería | T-53, T-54 | por asignar | [ ] |

## F7 Bonus Territorios

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-58 | Implementar la alerta por lluvia cuando supera el umbral de la zona | FR-027 | Debería | T-20, T-25 | por asignar | [ ] |
| T-59 | Enviar notificaciones simuladas solo a hogares autorizados | FR-028, NFR-008 | Debe | T-30, T-58 | por asignar | [ ] |
| T-60 | Generar la ficha imprimible para la familia | FR-029 | Debería | T-55 | por asignar | [ ] |
| T-61 | Integrar el pronóstico de Open-Meteo | FR-030, IR-005 | Podría | T-25 | por asignar | [ ] |
| T-62 | Cargar los barrios del POT desde datos abiertos | IR-006 | Podría | T-23 | por asignar | [ ] |
| T-63 | Ejecutar las pruebas del bonus | TC-005 | Debería | T-58, T-59 | por asignar | [ ] |

## F8 App de campo con Pears

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-64 | Mostrar la lista de visitas del técnico | FR-042 | Debería | T-25, T-32 | por asignar | [ ] |
| T-65 | Implementar el formulario de visita sin conexión, con almacenamiento cifrado | FR-043, NFR-013, NFR-019, DR-004 | Debería | T-64 | por asignar | [ ] |
| T-66 | Sincronizar las visitas entre pares | FR-044 | Debería | T-65 | por asignar | [ ] |
| T-67 | Recalcular el puntaje del inmueble tras cada visita | FR-045 | Debería | T-07, T-66 | por asignar | [ ] |
| T-68 | Distribuir la app de campo por enlace `pear://` | FR-048 | Debería | T-65 | por asignar | [ ] |
| T-69 | Compartir las capas y el plan por Hyperdrive de solo lectura | FR-049 | Podría | T-20, T-26, T-68 | por asignar | [ ] |
| T-70 | Ejecutar las pruebas de la app de campo | TC-008 | Debería | T-66, T-67 | por asignar | [ ] |

## F9 Entregables y cierre

| ID | Tarea | Requisitos | Prioridad | Depende de | Responsable | Estado |
|---|---|---|---|---|---|---|
| T-71 | Escribir el README con la instalación (backend, frontend, base de datos, variables y runtime de Pear) | Entregables de `idea.md` §7 y §9 | Debe | T-47, T-48 | por asignar | [ ] |
| T-72 | Crear el diagrama de la ruta de datos e inferencia | Entregable del reto QVAC (`idea.md` §9) | Debe | T-51 | por asignar | [ ] |
| T-73 | Escribir el documento de integración (máximo 3 páginas; Ley 1523, art. 45) | Entregable 4 de `idea.md` §7 | Debe | T-26, T-47 | por asignar | [ ] |
| T-74 | Preparar el pitch de 5 minutos con demo en vivo, video de respaldo y aviso de que los datos son sintéticos | CR-004 | Debe | T-57, T-63, T-66 | por asignar | [ ] |
| T-75 | Publicar el repositorio público (`dorelysm/datos_y_territorio`, ya público) | Sin ID (`idea.md` §11) | Debe | Ninguna | por asignar | [x] |
| T-76 | Confirmar la presentación a los dos retos | Sin ID (`idea.md` §11) | Debe | Ninguna | por asignar | [ ] |
| T-77 | Preparar las preguntas para la mentoría (canal oficial de alertas, observatorio virtual, validación de pesos) | Sin ID (`idea.md` §10 y §11) | Debería | Ninguna | por asignar | [ ] |

## Trabajo futuro (fuera de este plan)

Decidido el 9 de diciembre de 2026 (`idea.md` §11). No forma parte de las tareas anteriores.

- Versión completa del documento de integración con catastro, SISBÉN, POT y sistemas de emergencias. La versión de máximo 3 páginas sí se entrega (T-73).
- Tabla de costos de operación, manual del funcionario y escalamiento a toda la ciudad.
- Ejecución en hardware local con el SDK de QVAC, y acceso remoto con Holesail (IR-004, Podría). La ejecución local queda descartada para la entrega.
- Historia de la zona protagonista para el pitch.
- Capacidades de QVAC con el SDK: consulta por voz y búsqueda semántica sobre los documentos de la Oficina de Gestión del Riesgo.
- Cruce con el catastro real (UBIBAQ y `codigo_predial`).

## Cómo usar este plan

- Al terminar una tarea, cambia su estado de `[ ]` a `[x]` en la tabla de su fase y actualiza el resumen.
- Escribe el responsable de cada tarea en la columna Responsable.
- Cada tarea pendiente tiene un issue en GitHub cuyo título empieza con su ID (por ejemplo, `T-05`), con etiquetas de fase y prioridad. Al cerrar el issue, marca la tarea como hecha aquí. Las tareas ya hechas de F0 y T-75 no tienen issue.
