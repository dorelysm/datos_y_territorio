# Reporte de limpieza de datos

Generado con datos sintéticos del reto (fecha de referencia: 2026-12-09). Solo contiene conteos e identificadores sintéticos; no incluye datos de hogares.

## 1. Filas por archivo

| Archivo | Filas leídas | Filas limpias |
|---|---|---|
| inmuebles.csv | 915 | 910 |
| hogares.csv | 1220 | 1220 |
| eventos_historicos.csv | 140 | 140 |
| estaciones_lluvia.csv | 4 | 14 |
| lluvia_horaria_sep2026.csv | 2880 | 2880 |
| costos_referencia.csv | 8 | 8 |
| zonas_amenaza.geojson | 35 | 35 |

## 2. Errores corregidos

### 2.1 Duplicados (FR-002)

- Cantidad: 5
- Ids: INM-00033, INM-00122, INM-00210, INM-00307, INM-00739
- Tratamiento: Se conserva la primera fila de cada fila exactamente repetida.
- Filas antes: 915; filas después: 910

### 2.1b Ids repetidos con contenido distinto

- Cantidad: 0
- Tratamiento: No se eliminan filas; se marca id_conflicto para revisión manual.

### 2.2 Coordenadas invertidas (FR-003)

- Cantidad: 3
- Ids: INM-00067, INM-00142, INM-00259
- Tratamiento: Si la latitud queda fuera de 10.8-11.1 y la longitud cae en ese rango, se intercambian latitud y longitud y se marca coordenadas_corregidas.
- Filas sin latitud o longitud: 0

### 2.3 Barrios normalizados (FR-004)

- Cantidad: 6
- Ids: INM-00020, INM-00045, INM-00083, INM-00296, INM-00483, INM-00590
- Tratamiento: Se busca el barrio sin distinguir mayúsculas ni tildes en la lista canónica del GeoJSON y se usa su grafía canónica; si no aparece, formato título y bandera barrio_no_reconocido.
- Filas que venian en MAYÚSCULAS: 6
- Filas con barrio en mayúsculas después: 0
- Barrios no reconocidos: ninguno

### 2.4 Valores imputados (FR-005)

- Cantidad: 37
- Ids: INM-00020, INM-00028, INM-00043, INM-00088, INM-00117, INM-00130, INM-00145, INM-00150, INM-00185, INM-00249, INM-00260, INM-00318, INM-00339, INM-00353, INM-00378, INM-00380, INM-00407, INM-00414, INM-00417, INM-00419, INM-00478, INM-00479, INM-00501, INM-00516, INM-00528, INM-00533, INM-00545, INM-00563, INM-00579, INM-00607, INM-00610, INM-00769, INM-00772, INM-00790, INM-00804, INM-00830, INM-00840
- Tratamiento: estado_estructural y material_predominante vacíos se llenan con la moda de su id_zona; en empate gana el valor mas vulnerable (orden de idea.md). Se marcan dato_imputado y campos_imputados. No se imputan los vacíos esperados (codigo_predial y avalúo de informales, distancias que no aplican, fecha_ultima_visita).
- material_predominante: 15 celdas
- estado_estructural: 22 celdas
- Inmuebles con al menos un campo imputado: 37
- Sin id_zona (se usó la moda global): ninguno

### 2.5 Construcciones nuevas (FR-006)

- Cantidad: 41
- Ids: INM-00016, INM-00020, INM-00063, INM-00100, INM-00120, INM-00170, INM-00181, INM-00236, INM-00290, INM-00329, INM-00344, INM-00349, INM-00410, INM-00414, INM-00440, INM-00443, INM-00451, INM-00485, INM-00535, INM-00545, INM-00547, INM-00549, INM-00562, INM-00590, INM-00593, INM-00617, INM-00621, INM-00626, INM-00657, INM-00694, INM-00697, INM-00698, INM-00745, INM-00758, INM-00759, INM-00763, INM-00777, INM-00801, INM-00811, INM-00831, INM-00889
- Tratamiento: construccion_nueva si el año es 2026; sin_visita si fecha_ultima_visita esta vacia (en todos los inmuebles).
- Construcciones nuevas sin visita técnica: 30
- Inmuebles sin visita (todos): 290

### 2.6 Visita técnica prioritaria

- Cantidad: 66
- Ids: INM-00016, INM-00020, INM-00028, INM-00043, INM-00063, INM-00088, INM-00100, INM-00117, INM-00120, INM-00130, INM-00145, INM-00150, INM-00170, INM-00181, INM-00185, INM-00236, INM-00249, INM-00260, INM-00290, INM-00318, INM-00339, INM-00344, INM-00349, INM-00353, INM-00378, INM-00380, INM-00407, INM-00414, INM-00417, INM-00419, INM-00440, INM-00451, INM-00478, INM-00479, INM-00501, INM-00516, INM-00528, INM-00533, INM-00535, INM-00545, INM-00547, INM-00549, INM-00562, INM-00563, INM-00579, INM-00590, INM-00607, INM-00610, INM-00617, INM-00621, INM-00626, INM-00697, INM-00698, INM-00758, INM-00759, INM-00763, INM-00769, INM-00772, INM-00777, INM-00790 ... (+6 más)
- Tratamiento: Inmueble con dato imputado o construcción nueva sin visita.

## 3. Validaciones cruzadas (FR-007)

### 3.1 Personas del inmueble vs hogares

- Cantidad: 0
- Tratamiento: Solo se reporta; no se modifica ningún valor.

### 3.2 Punto fuera del polígono de su zona

- Cantidad: 0
- Tratamiento: Solo se reporta (distancia en metros, EPSG:9377). Un punto a 1 m o menos del polígono se considera dentro (borde). Los puntos con nivel 'baja' quedan fuera de los polígonos por definición y no se cuentan.

### 3.3 nivel_amenaza vs polígono

- Cantidad: 2
- Ids: INM-00704, INM-00844
- Tratamiento: Solo se reporta. Niveles compatibles: dentro del polígono alta -> alta; dentro de media -> media; fuera de ambos -> baja. Un punto a 1 m o menos de un borde (EPSG:9377) es compatible con los dos niveles contiguos. Hay desajuste solo si el nivel declarado no está entre los compatibles.
- INM-00704: declarado media, compatibles según polígono: {alta}
- INM-00844: declarado media, compatibles según polígono: {alta}

### 3.4 Hogares sin inmueble

- Cantidad: 0
- Tratamiento: Solo se reporta; los hogares se conservan en su tabla.

## 4. Evento con fecha futura

### Eventos históricos

- Cantidad: 1
- Ids: EVT-0133
- Tratamiento: Fecha posterior a la fecha de referencia (2026-12-09); se marca fecha_futura y se conserva la fila.
- EVT-0133: 2026-12-13

### Barrios de eventos normalizados

- Cantidad: 0
- Tratamiento: Se busca el barrio sin distinguir mayúsculas ni tildes en la lista canónica del GeoJSON y se usa su grafía canónica; si no aparece, formato título y bandera barrio_no_reconocido.
- Filas que venian en MAYÚSCULAS: 0
- Filas con barrio en mayúsculas después: 0
- Barrios no reconocidos: ninguno

### Fechas de eventos no interpretables

- Cantidad: 0
- Tratamiento: Se dejan vacías y se reportan.

## 5. Otras tablas

### Estaciones

- Cantidad: 14
- Ids: EST-01, EST-02, EST-03, EST-04
- Tratamiento: zonas_cubiertas pasa a una tabla larga (una fila por estacion y zona).

### Lluvia horaria

- Cantidad: 0
- Tratamiento: fecha_hora se convierte a fecha y hora; las no válidas quedan vacías y se reportan (estación | valor original).
