# Plan de prevención (F2)

Código: `pipeline/plan.py`. Se ejecuta con `python -m pipeline.plan` y, tras cada corrida del modelo, desde `api/recalculo.py` (mismo cerrojo, corrida ligera). Resultados: tabla `plan_prevencion`, `data/salidas/plan_prevencion.csv` y `data/salidas/plan_meta.json` (también en `parametros`, clave `plan_meta`). Solo agregados: nunca valores de hogares. Fuentes: `docs/referencias.md`.

## Medida por inmueble

Cada inmueble recibe una sola medida: la primera regla que cumple. La regla queda en la fila del plan.

| Id | Medida | Condición | Efecto en el recálculo |
|---|---|---|---|
| R1 | Reubicar | Crítico, amenaza alta, pendiente > 45 % o a menos de 30 m del cauce, y estado malo o material precario (bahareque, madera, recuperados) | Exposición = 0. Seguimiento inicial «pendiente de concepto técnico» |
| R2 | Mitigar | Crítico o alto en una zona con al menos 5 inmuebles críticos o altos, o con el 20 % o más de la zona | Obra colectiva de la zona; si el estado es regular o malo, o el material precario, mejoramiento (estado bueno, material concreto) |
| R2b | Mitigar (mejoramiento individual) | Crítico o alto que no cumple R1, R2 ni R3 | Solo mejoramiento |
| R3 | Vigilar y controlar la ocupación | Construcción nueva de 2026, sin visita técnica o con datos imputados | Sin cambio de puntaje; costo = visita técnica |
| R4 | Comunicar a las familias | Resto (medios y bajos) | Sin cambio de puntaje ni costo |

Obra colectiva (una por zona, según su amenaza) y su efecto sobre todos los inmuebles de la zona, también los de R3 y R4: deslizamiento, muro y drenaje, amenaza × 0,6; inundación, canalización y limpieza de cauce, amenaza × 0,6; incendio forestal, franja cortafuego, amenaza × 0,5. Las zonas con amenaza de otra familia no admiten obra y sus críticos o altos pasan a R3 o R2b.

El puntaje se recalcula con los componentes del modelo, con los mismos pesos y umbrales de nivel de la corrida. Un inmueble sin efecto conserva su puntaje y nivel.

## Prioridad de la zona

`prioridad = Σ puntaje × (1 + vulnerables / personas)` sobre sus inmuebles críticos y altos `+ 10 × eventos de la zona / máximo entre zonas`. Los vulnerables (menores de 5, adultos mayores, discapacidad) pesan hasta el doble. Orden de mayor a menor; las filas del plan van por zona y, dentro de ella, Reubicar, Mitigar, Vigilar, Comunicar. Cada fila es un grupo (zona × medida) con inmuebles, personas, vulnerables, críticos antes y después, y costo.

El resumen (`/api/plan/resumen`, versión 2) agrega a cada zona `justificacion` (riesgo ponderado, eventos y su aporte, índice de prioridad, inmuebles por nivel, puntaje medio y máximo, si califica para obra y total de zonas) y `poblacion` (personas de la zona, en riesgo crítico o alto, vulnerables, menores de 5, adultos mayores y personas con discapacidad en ese riesgo, y personas protegidas). Son solo totales por zona; no incluyen datos de hogares. Si el resumen guardado es de una versión anterior, el arranque recalcula el plan.

## Meta de reducción e indicadores

Por zona y en total: críticos antes y después, inmuebles que bajan de nivel, personas y personas vulnerables protegidas (en inmuebles que dejan de ser críticos o altos), y vulnerables en riesgo crítico o alto que quedan sin proteger.

## Costos

Costos unitarios de `costos_referencia.csv`: reubicación y mejoramiento por vivienda; visita técnica por inmueble en R3; obras por cantidad estimada:

- Ladera: frente = perímetro de la zona × 0,5 m (muro y drenaje).
- Inundación: longitud de los cauces de la zona dentro de ella; si no hay, la de cualquier cauce que cruce la zona; si tampoco, perímetro × 0,5. Canalización más 1 año de limpieza.
- Incendio: franja cortafuego = 10 % del área de la zona.

La obra solo se ejecuta (efecto y costo) en zonas que califican y tienen al menos un inmueble en R2. El costo de la obra se asigna al grupo Mitigar de la zona. Se reporta el total, por medida, por zona, por persona protegida y, por zona, mitigar vs. reubicar (costo por inmueble de cada opción; solo R2, sin el mejoramiento individual de R2b). Si mitigar cuesta más que reubicar por inmueble, la zona lleva `alerta_costo` (p. ej. «mitigar cuesta 7,2 veces más que reubicar por inmueble»); con estos costos de referencia ocurre en 10 de las 11 zonas con obra, sobre todo en inundación, donde la canalización domina.

## Sensibilidad al supuesto de la obra

Los críticos pasan de 46 a 0 porque así lo supone el factor de obra (× 0,6; cortafuego × 0,5), no porque se haya medido la eficacia de las obras. Con factores menos optimistas (× 0,8; cortafuego × 0,7), quedan 3 críticos y las personas protegidas bajan de 1 289 a 1 152 (vulnerables de 454 a 405). Ambos escenarios se guardan en `plan_meta` (`sensibilidad_obra`).

## Limitaciones

- Inmuebles sin `id_zona` quedan fuera del plan y de sus totales (`inmuebles_sin_zona_excluidos` los cuenta; hoy 0).

- Costos de referencia: sin suelo, diseño, interventoría ni inflación; las longitudes son estimaciones geométricas. La canalización domina el total.
- Los efectos (× 0,6, × 0,5) son supuestos, no mediciones de eficacia; la meta es una estimación.
- Reubicar es una propuesta: la declaratoria de riesgo no mitigable la hace la entidad. Un dato faltante de pendiente o distancia no cumple R1.
- Vulnerables = suma de categorías (una persona en dos categorías cuenta dos veces), acotada a las personas del hogar.
- El seguimiento inicial («identificado» o «pendiente de concepto técnico») solo se crea para inmuebles sin historial; nunca pisa estados de campo.
