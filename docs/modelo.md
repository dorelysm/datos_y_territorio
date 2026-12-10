# Modelo de riesgo (F1)

Código: `pipeline/modelo.py`. Se ejecuta con `python -m pipeline.modelo`, tras cada carga de datos, de visitas de campo y de cambio de parámetros (`api/recalculo.py`). Resultados: tabla `resultados_riesgo`, `data/salidas/resultados_riesgo.csv` y `data/salidas/modelo_meta.json` (pesos estimados y usados, validación y banderas). Fuentes: ver `docs/referencias.md`.

## Fórmula

```
Riesgo = A × (w1·VF + w2·VS) × E        cada componente en 0..1;  puntaje = 100 × Riesgo
```

Se guardan los cuatro componentes en 0..1 (la API los entrega en 0..100), el puntaje (0..100), el nivel, la posición (1 = mayor puntaje) y las 3 variables que más pesan.

## Componentes

**Amenaza A** (por inmueble, 0..100 y luego /100): `A = 0,40·A0 + 0,30·F + 0,30·I`.
- A0 desde `nivel_amenaza` del inmueble: baja 25, media 60, alta 100. Faltante o desconocido: 60 (bandera).
- F (zona y familia de amenaza): eventos por año de la familia de la zona (inundación = inundación, encharcamiento, arrastre por corriente; deslizamiento = deslizamiento, agrietamiento de viviendas, caída de muro; incendio forestal = incendio de cobertura vegetal, incendio que alcanzó viviendas), sobre los años 2015 hasta el último año con eventos. Escala min-max entre zonas de la misma familia; si todas valen igual, 50. Se excluyen eventos con fecha futura.
- I (zona): por evento `100·(Ha+Hd+Pa+Ph)/4` con viviendas afectadas, destruidas, personas afectadas y heridas como proporción de los totales de la zona (viviendas = inmuebles de la zona; personas = suma de `num_personas` de sus inmuebles; cada proporción acotada a 1). `I = 0,5·media + 0,5·máximo`. Sin eventos: 0 (bandera).
- La recurrencia (mediana de días entre eventos) y los factores del sitio (pendiente, distancia al cauce o a la vegetación) no entran en A, para no contar dos veces; la recurrencia queda en `modelo_meta.json` como explicación.

**Vulnerabilidad física VF**: 25 % material, 25 % estado estructural, 15 % ocupación informal, 15 % eventos previos (`min(n,4)/4`), 10 % falta de protección, 10 % construcción nueva sin visita.

| Variable | Valores |
|---|---|
| Material | bloque/concreto 0 · mixto 0,5 · bahareque 0,7 · madera 0,8 · materiales recuperados 1 (desconocido: 0,7) |
| Estado | bueno 0 · regular 0,5 · malo 1 (desconocido: 0,5) |
| Ocupación | formal 0 · informal 1 (desconocido: 0,5) |
| Protección | inundación: sin alcantarillado 1; deslizamiento: sin muro 1; incendio 0; dato vacío 0,5 |

**Vulnerabilidad social VS** (informe de vulnerabilidad social). Por hogar, escala 1..5: demográfica D (media de las clases de las proporciones de menores de 5, adultos mayores y personas con discapacidad: 0 % → 1, ≤5 % → 2, ≤10 % → 3, ≤20 % → 4, >20 % → 5), SISBÉN S (A 5 · B 4 · C 3 · D 1 · «sin encuesta» = desconocido: se omite y se renormalizan los pesos, según el informe; idea.md había propuesto 0,75) y tenencia T (propia 1 · arriendo, familiar o cedida 3 · posesión sin título 5). `VS_hogar = 0,50·D + 0,35·S + 0,15·T`; si falta un indicador se omite y los pesos se renormalizan. Pasa a 0..100 con `(VS−1)/4·100`. El inmueble toma la media de sus hogares ponderada por personas. Sin hogares: VS = 0 (bandera; E también es 0 si no hay personas). Los datos de hogares están cifrados: se descifran solo en memoria dentro de `calcular` y nunca se registran ni se exportan.

**Exposición E**: `0,4 + 0,6·min(personas, 8)/8`; 0 si no vive nadie, salvo uso comercial, mixto o institucional sin personas, que vale 0,2 (hay actividad y trabajadores aunque no haya residentes). Un inmueble solo residencial sin personas sigue en 0. El estrato **no** entra en la vulnerabilidad social (el informe del equipo lo excluye; idea.md lo proponía).

## Pesos w1 y w2

Estimación (sin circularidad): regresión de Poisson sin intercepto y con coeficientes no negativos, `eventos_previos ~ β1·X1 + β2·X2`, con `X1 = A'·VF'·E` y `X2 = A'·VS·E`, donde A' = A0/100 (sin historial de zona) y VF' excluye `eventos_previos`. Se resuelve con actualizaciones multiplicativas (numpy, sin dependencias nuevas). `w1 = β1/(β1+β2)`. Intervalo del 95 % con 200 remuestreos bootstrap. Piso normativo: si `w2` estimado < 0,3 se usa 0,3 (Ley 1523). Si el administrador fijó pesos en `/api/admin/parametros`, esos tienen prioridad; si el ajuste falla se usan 0,6 y 0,4.

Última corrida sobre `data/processed` (valores en `data/salidas/modelo_meta.json`): w1 estimado 0,314 (IC95 % 0,228–0,380), w2 estimado 0,686; usados los mismos (el piso no se activó). Antes de dar E = 0,2 a los inmuebles comerciales sin personas el ajuste daba w1 ≈ 0,20 y w2 ≈ 0,80: el resultado es sensible a ese tipo de decisión y es contraintuitivo que la vulnerabilidad social domine; refleja cómo se generó el sample sintético.

## Niveles

Los umbrales del puntaje se calibran en cada corrida con la distribución real: crítico ≥ P95, alto ≥ P80, medio ≥ P50, bajo por debajo (redondeados a 1 decimal; se guardan en `modelo_meta.json`). Si el administrador cambió alguna vez `umbrales_nivel`, esos valores mandan. Última corrida: medio 14,2 · alto 21,9 · crítico 29,2 → bajo 455, medio 273, alto 136, crítico 46. Los valores 20/35/50 que siembra la pantalla de parámetros **no se aplican** mientras el administrador no los cambie; los umbrales y pesos vigentes y su origen se consultan en `GET /api/riesgo/modelo` y en `modelo_meta.json`. Componentes del diamante: muy baja 0–19, baja 20–39, media 40–59, alta 60–79, muy alta 80–100.

## Validación

- **Con eventos retenidos** (honesta): historial de zona (F, I) y ajuste de w solo con eventos hasta 2024-12-31; se compara con los 16 eventos de 2025–2026 (9 de las 14 zonas con al menos uno). Spearman entre puntaje medio de la zona y su número de eventos 2025–2026: −0,29; AUC de zona con evento: 0,33 (zonas) y 0,44 (inmuebles según su zona; 0,437). Es decir, **el modelo no predice los eventos retenidos** con tan pocos eventos y datos sintéticos. Limitación: `eventos_previos` del inmueble no tiene fecha, así que el objetivo del ajuste incluye eventos posteriores al corte (el puntaje de esta corrida omite ese término de VF).
- **En muestra (optimista)**: Spearman puntaje vs `eventos_previos` 0,17 (0,16 sin el historial).
- Sensibilidad: el orden de las zonas cambia poco para w1 entre 0,3 y 0,8 (Spearman 0,88 a 1,00 frente al orden con los pesos usados); ZI-05, ZD-04 y ZI-01 (o ZI-07 con w1 ≥ 0,6) encabezan. Zonas con mayor puntaje medio: ZI-05 (21,6), ZD-04 (19,8), ZI-01 (17,0).

## Explicación (top 3)

Aporte de cada variable = puntos que se perderían al anularla (el puntaje es lineal en cada término). Se muestran las tres mayores con texto corto, por ejemplo «estado estructural malo», «zona con 11 eventos», «8 personas expuestas». Las de vulnerabilidad social se dicen en términos cualitativos, sin valores de hogares.

## Cómo leer el diamante

Cuatro rombos: arriba amenaza, izquierda vulnerabilidad física (inmueble), derecha vulnerabilidad social (personas), abajo exposición. Cada uno muestra su valor de 0 a 100 y se pinta con la escala de cinco pasos (de crema, muy baja, a vinotinto, muy alta). Un rombo rayado significa «sin dato». El diamante es solo para zonas: en el panel de zonas se ve el promedio de cada zona. La ventana de un inmueble muestra su nivel de amenaza y, como texto, su puntaje, su nivel de riesgo y las tres variables que más pesan. Solo lo ven analista y administrador.

## Limitaciones

- Las fórmulas de vulnerabilidad física y de exposición aún no están definidas por el equipo: son la propuesta de `idea.md`, pendientes del documento del equipo.
- La amenaza se diferencia dentro de una zona solo por `nivel_amenaza`; las variables del sitio (pendiente, distancia al cauce o a la vegetación) se excluyen para no contar dos veces.
- Un inmueble tiene una sola amenaza (no hay multiamenaza).
- Escalas relativas: F es min-max entre zonas («100 = la peor zona de la muestra»); no son probabilidades físicas. I usa los totales del sample como denominadores.
- No hay datos de capacidad de respuesta (enfoque de la Ley 1523).
- Los datos imputados se tratan como observados salvo la bandera `dato_imputado` (visible en el popup del inmueble).
- Datos sintéticos: los pesos estimados reflejan el generador (w1 ≈ 0,3 / w2 ≈ 0,7, contraintuitivo) y la validación con eventos retenidos es débil.
- Un inmueble sin hogares registrados tiene VS = 0.
- El recálculo es síncrono (unos 3 s con el sample); desde la API se hace una corrida ligera (sin bootstrap ni validación retenida, que se conservan de la última corrida completa con `python -m pipeline.modelo`), con un cerrojo por proceso: si hay otro en curso, los resultados quedan marcados como desactualizados. Cada recálculo se registra en la bitácora.
- Tras recalcular el modelo el plan de prevención queda marcado como desactualizado (409 en `/api/plan`) hasta que F2 lo recalcule.
