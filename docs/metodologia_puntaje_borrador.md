1. Variables generales (aplican a las tres amenazas)
Estas variables se calculan a partir de eventos_historicos.csv.
Variable	Campos del diccionario que utilizaríamos	Cálculo automático
Frecuencia histórica	id_evento, fecha, tipo_evento, id_zona	Contar los eventos por zona y tipo de amenaza durante el periodo analizado.
Recurrencia temporal	fecha, id_zona, tipo_evento	Calcular el promedio de tiempo entre eventos consecutivos de una misma zona.
Intensidad histórica	viviendas_afectadas, viviendas_destruidas, personas_afectadas, personas_heridas	Calcular la proporción de viviendas y personas afectadas respecto al total de viviendas y personas de la zona.
Distribución espacial de eventos	latitud, longitud, id_zona, barrio	Identificar dónde se han concentrado los eventos y comprobar si se repiten en determinados sectores.

Importante: id_evento, fecha, tipo_evento e id_zona permiten contar y organizar eventos; no son puntuaciones independientes. Las coordenadas permiten analizar su distribución espacial.
A. Frecuencia histórica
Primero calculamos cuántos eventos ha tenido cada zona:
\[
F_z=\frac{N_z}{T}
\]

- \(N_z\): número de eventos registrados en la zona.
- \(T\): años cubiertos por los registros.
- \(F_z\): eventos promedio por año.
Después convertimos ese resultado a una escala de 0 a 100, comparando zonas de la misma amenaza:
\[
F_{score}=100\times\frac{F_z-F_{min}}{F_{max}-F_{min}}
\]

Si todas las zonas tienen la misma frecuencia, se asigna el mismo valor a todas, en vez de dividir entre cero.
B. Recurrencia temporal
Calculamos los días transcurridos entre eventos consecutivos:
\[
D_z=\frac{\sum_{i=1}^{n-1}(fecha_{i+1}-fecha_i)}{n-1}
\]

Para convertirlo en puntuación, usamos una relación inversa: cuanto menor sea el intervalo promedio entre eventos, mayor será la puntuación.
\[
D_{score}=100\times\left(1-\frac{D_z-D_{min}}{D_{max}-D_{min}}\right)
\]

Esta variable solo se calcula si hay al menos dos eventos en la zona. Si hay uno o ninguno, se registra como información insuficiente, no como riesgo cero.
C. Intensidad histórica
Aquí debemos utilizar los datos de afectación y no solamente contar eventos.

Primero calculamos cuatro proporciones:
\[
H_a=\frac{\text{viviendas afectadas}}{\text{total de viviendas de la zona}}
\]

\[
H_d=\frac{\text{viviendas destruidas}}{\text{total de viviendas de la zona}}
\]

\[
P_a=\frac{\text{personas afectadas}}{\text{total de personas de la zona}}
\]

\[
P_h=\frac{\text{personas heridas}}{\text{total de personas de la zona}}
\]

Los denominadores se obtienen sumando los datos de inmuebles.csv correspondientes a cada zona.

Para obtener una intensidad por evento, propongo inicialmente:
\[
I_e=100\times\frac{H_a+H_d+P_a+P_h}{4}
\]

Y para obtener la intensidad histórica de la zona:
\[
I_z=0.5\times PROMEDIO(I_e)+0.5\times MAX(I_e)
\]

Así consideramos tanto la afectación habitual como el evento más severo registrado.

Los coeficientes 0.5 y 0.5 son una decisión inicial de diseño, no valores que provengan del diccionario. Además, las viviendas destruidas forman parte de las afectadas, por lo que esta fórmula les da un peso adicional deliberado; si no queremos ese efecto, podemos ajustar el indicador.

2. Variables específicas según el tipo de amenaza
Estas variables permiten que el modelo no trate de la misma manera una inundación, un deslizamiento y un incendio forestal.
Amenaza	Variable específica	Campos del diccionario	Cómo calcularla
Inundación	Intensidad de lluvia histórica	lluvia_mm_24h	Promedio y máximo de lluvia registrada en eventos de inundación por zona.
Inundación	Proximidad al cauce	distancia_cauce_m	A menor distancia al cauce, mayor puntuación de susceptibilidad.
Deslizamiento	Pendiente del terreno	pendiente_terreno_pct	A mayor pendiente, mayor puntuación de susceptibilidad.
Deslizamiento	Intensidad de lluvia histórica	lluvia_mm_24h	Promedio y máximo de lluvia registrada en eventos de deslizamiento por zona.
Incendio forestal	Proximidad a la vegetación	distancia_vegetacion_m	A menor distancia a la cobertura vegetal, mayor puntuación de susceptibilidad.

¿Cómo convertirlas matemáticamente a 0–100?
Para las variables donde un valor mayor significa mayor amenaza —pendiente y lluvia— podemos utilizar:
\[
S=100\times\frac{x-x_{min}}{x_{max}-x_{min}}
\]

Para las variables donde un valor menor significa mayor amenaza —distancia al cauce y distancia a vegetación—:
\[
S=100\times\frac{x_{max}-x}{x_{max}-x_{min}}
\]

En ambos casos se limita el resultado al intervalo 0–100.

Una advertencia: estas fórmulas generan puntuaciones relativas a los datos disponibles, no umbrales físicos universales. Los mínimos y máximos deben calcularse separadamente para cada tipo de amenaza y revisarse para evitar que valores atípicos distorsionen la escala.
3. ¿Cuál sería la fórmula final de amenaza?
Tenemos dos formas de construirla, dependiendo de cuánto queramos aprovechar el campo nivel_amenaza que ya viene en el archivo.
Opción recomendada para el prototipo: aprovechar el nivel de amenaza entregado

Si el mapa de amenaza ya proporciona una clasificación espacial, utilizamos:
\[
\boxed{A=0.40A_0+0.30F+0.30I}
\]

Donde:
- \(A_0\): puntuación del nivel_amenaza.
- \(F\): frecuencia histórica normalizada.
- \(I\): intensidad histórica.
Puntuaciones iniciales de A₀: baja = 25, media = 60, alta = 100. Los pesos son propuestas metodológicas que deberán validarse.

Si en cambio queremos reconstruir la amenaza a partir de las variables originales, utilizaríamos:
\[
\boxed{A=0.30F+0.30I+0.40S}
\]

Donde \(S\) es la puntuación de las variables específicas de cada amenaza.

No recomiendo sumar simultáneamente nivel_amenaza, pendiente, distancia al cauce y distancia a vegetación sin comprobar cómo se construyó el mapa original. Podríamos estar contando dos veces la misma condición territorial.
4. Qué información nos falta para que el modelo sea realmente sólido
El diccionario tiene limitaciones que debemos reconocer:
Amenaza	Información que sería ideal tener y no aparece en el diccionario
Inundación	Profundidad y velocidad del agua, extensión y duración de la inundación.
Deslizamiento	Tipo de movimiento, volumen desplazado, velocidad y características geotécnicas.
Incendio forestal	Área quemada, intensidad del fuego, velocidad de propagación y condiciones del viento.

Por tanto, con los archivos entregados podemos construir un índice de amenaza basado en registros históricos y variables de susceptibilidad, pero no calcular probabilidades físicas reales de ocurrencia.

Mi propuesta es que implementemos inicialmente la primera fórmula:
\[
\boxed{A=0.40A_0+0.30F+0.30I}
\]

Y que las variables específicas sirvan para validar y enriquecer la caracterización de cada amenaza, sin duplicar información ya incorporada en el mapa.

Así tendremos una metodología automatizable, reproducible y explicable ante el jurado.