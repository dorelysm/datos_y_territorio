# Requerimientos funcionales {#sec:funcionales}

Cada tarjeta muestra el requerimiento, sus atributos, los criterios de aceptación con los que se decide si se cumple y, cuando ayuda, su justificación y dependencias. La prioridad sigue el método MoSCoW: *Debe* es obligatorio para la entrega; *Debería* se construye si el plazo lo permite; *Podría* es deseable.

## Carga y limpieza de datos {#sec:limpieza}

El sample trae errores intencionales que forman parte de la evaluación: 5 inmuebles duplicados, 3 con latitud y longitud invertidas, 6 barrios en mayúsculas, 37 vacíos en material o estado estructural y 41 construcciones de 2026 en zona de amenaza, la mayoría sin visita técnica.

```{=requirements}
filter: {ids: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008]}
```

## Modelo de riesgo {#sec:modelo}

El modelo es estadístico, explicable y reproducible. Sigue la ecuación del reto, con cada componente entre 0 y 1 y `w1 + w2 = 1`; el resultado se multiplica por 100:

```text
Riesgo = Amenaza × (w1 · Vuln. física
                  + w2 · Vuln. social) × Exposición
```

**Estimación de w1 y w2.** Se ajusta una regresión de Poisson de los eventos registrados en cada inmueble (`eventos_previos`) sobre los términos `A·VF·E` y `A·VS·E`, con coeficientes no negativos, y se normalizan para que sumen 1 (@FR-046). Para no ser circular, durante la estimación la vulnerabilidad física excluye `eventos_previos` y la amenaza excluye el historial de la zona. Como los eventos dependen más de la amenaza y la vivienda que de quién vive en ella, w2 tiene un piso normativo de 0,3. La validación usa validación cruzada, remuestreo y análisis de sensibilidad (@FR-047). Los datos son sintéticos: en operación real los pesos se reestiman con datos de la entidad.

Los pesos internos de cada componente (@tbl:modelo) son criterio experto y se validan con el experto en gestión del riesgo.

| Componente | Variable | Peso | Escala |
|:-----------|:---------|-----:|:-------|
| Amenaza | Nivel de amenaza del sitio | 50 % | alta 1,0; media 0,6; baja 0,3 |
| Amenaza | Factor del tipo de amenaza | 30 % | inundación: cercanía al cauce hasta 300 m; deslizamiento: pendiente hasta 60 %; incendio: cercanía a la vegetación hasta 250 m |
| Amenaza | Historial de eventos de la zona (se excluye al estimar w1 y w2) | 20 % | normalizado frente a la zona con más eventos |
| Vuln. física | Material predominante | 25 % | concreto 0; mixto 0,5; bahareque 0,7; madera 0,8; recuperados 1,0 |
| Vuln. física | Estado estructural | 25 % | bueno 0; regular 0,5; malo 1,0 |
| Vuln. física | Ocupación informal | 15 % | sí 1; no 0 |
| Vuln. física | Eventos previos en el inmueble (se excluye al estimar w1 y w2) | 15 % | hasta 4 eventos |
| Vuln. física | Falta de protección | 10 % | sin alcantarillado (inundación) o sin muro (deslizamiento) |
| Vuln. física | Construcción nueva sin visita | 10 % | sí 1; no 0 |
| Vuln. social | Proporción de personas vulnerables | 40 % | menores de 5, adultos mayores y discapacidad sobre el total |
| Vuln. social | Grupo SISBÉN del hogar más pobre | 30 % | A 1,0; B 0,75; C 0,4; D 0,1; sin encuesta 0,75 |
| Vuln. social | Tenencia | 15 % | posesión sin título 1,0; arriendo o familiar 0,6; propia 0,2 |
| Vuln. social | Estrato | 15 % | 1: 1,0; 2: 0,6; 3: 0,3 |
| Exposición | Personas en el inmueble | — | 0,4 + 0,6 × personas / 8 (máximo 8); 0 si no vive nadie o se reubica |

Table: Variables, pesos y escalas iniciales del modelo de riesgo. {#tbl:modelo}

Niveles iniciales: crítico desde 50, alto desde 35, medio desde 20 y bajo por debajo de 20. Los pesos y umbrales se calibran con la distribución del sample y se validan con el experto en gestión del riesgo; el administrador los puede ajustar con registro de cambios (@FR-036).

```{=requirements}
filter: {ids: [FR-009, FR-010, FR-011, FR-012, FR-013, FR-014, FR-046, FR-047]}
```

## Mapa y consulta del analista

```{=requirements}
filter: {ids: [FR-015, FR-016, FR-017, FR-018]}
```

## Plan de prevención por zona {#sec:plan}

| Medida | Regla | Efecto en el recálculo |
|:-------|:------|:-----------------------|
| Reubicar | Crítico, en polígono de amenaza alta y no mitigable: pendiente mayor a 45 % o a menos de 30 m del cauce, con estado malo o material precario. Queda pendiente de concepto técnico | Exposición = 0 |
| Mitigar | Zona con concentración de inmuebles críticos o altos cuya amenaza se reduce con obra colectiva (muro y drenaje, canalización o limpieza de cauce, franja cortafuego), más mejoramiento de vivienda | Obra: amenaza × 0,6 (cortafuego × 0,5). Mejoramiento: estado bueno y material concreto |
| Vigilar y controlar la ocupación | Construcciones nuevas de 2026, inmuebles sin visita técnica o con datos imputados, crecimiento informal | Sin cambio inmediato; se programa la visita |
| Comunicar a las familias | Inmuebles medios y bajos en zona de amenaza | Sin cambio; alertas y ficha para la familia |

Table: Reglas de asignación de medidas. {#tbl:reglas}

```{=requirements}
filter: {ids: [FR-019, FR-020, FR-021, FR-022, FR-023, FR-024, FR-025]}
```

## Funciones adicionales

Estas funciones corresponden a los bonus del reto Territorios Inteligentes; al menos una debe funcionar en la demo.

```{=requirements}
filter: {ids: [FR-026, FR-027, FR-028, FR-029, FR-030]}
```

## Roles, acceso y vista ciudadana

```{=requirements}
filter: {ids: [FR-031, FR-032, FR-033, FR-034, FR-035, FR-036, FR-037]}
```

## Inteligencia artificial local con QVAC {#sec:ia}

La IA explica y consulta; no decide el riesgo. Toda la inferencia se ejecuta con QVAC en el servidor de la organización del reto (@NFR-009, @CR-002), y nunca se le envían datos de hogares (@NFR-010). La ficha y las alertas siguen una guía de tono: qué pasa, qué hacer, cuándo y a quién llamar, en frases cortas y sin tecnicismos.

```{=requirements}
filter: {ids: [FR-038, FR-039, FR-040, FR-041]}
```

## Visitas de campo sin conexión con Pears {#sec:campo}

A diferencia de KoboToolbox y ODK, que sincronizan contra un servidor central, la app de campo sincroniza directamente entre pares.

```{=requirements}
filter: {ids: [FR-042, FR-043, FR-044, FR-045, FR-048, FR-049]}
```
