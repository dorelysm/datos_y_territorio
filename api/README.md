# Base de datos y API

## Qué es

- **Base de datos:** PostgreSQL 17 con PostGIS 3.5, en un contenedor de Docker.
- **API:** FastAPI (`api/`), que corre en tu máquina con uvicorn y lee y escribe esa base con SQLAlchemy 2 y GeoAlchemy2.

## Levantar la base

Necesitas Docker. Desde la raíz del repositorio:

```powershell
docker compose up -d db
docker compose ps
```

- Servicio de Compose: `db`. Contenedor: `territorio_db`. Imagen: `postgis/postgis:17-3.5`.
- Host: `127.0.0.1:5435` (variable `POSTGRES_PORT`). Dentro del contenedor, PostgreSQL escucha en 5432.
- Bases:
  - `territorio_previene`: desarrollo (`POSTGRES_DB`).
  - `territorio_test`: pruebas.
- `docker/init-db.sh` crea `territorio_test` y activa PostGIS en ambas bases. Solo corre cuando se inicializa el volumen `territorio_pgdata` por primera vez. Si el volumen ya existía, la base de pruebas no se crea sola: créala con los mismos comandos de `docker/init-db.sh` o borra el volumen con `docker compose down -v`. Ese comando **borra todos los datos**.
- Usuario, clave y nombre de base vienen de `POSTGRES_USER`, `POSTGRES_PASSWORD` y `POSTGRES_DB`. Docker Compose los lee del archivo `.env`. Si no existen, usa los valores por defecto de `docker-compose.yml`. La clave solo se aplica en la primera inicialización del volumen; cambiarla después en `.env` no cambia la clave de la base existente.

Para crear tu archivo de configuración:

```powershell
Copy-Item .env.example .env
```

El `.env` nunca se sube al repositorio.

## Variables de entorno

La API lee estas variables desde `.env` (`api/config.py`). Los valores por defecto aplican si no las defines.

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `ENTORNO` | `dev` | `dev` o `prod`. En `prod` la API no arranca si faltan secretos o son débiles: `SECRET_KEY` de al menos 32 caracteres, `DATA_ENCRYPTION_KEY`, `ADMIN_PASSWORD` de al menos 12, `DATABASE_URL` sin la clave de desarrollo, `CORS_ORIGINS` sin `localhost` y `CAMPO_INGEST_TOKEN` de al menos 32 si se define. |
| `DATABASE_URL` | `postgresql://territorio:…@localhost:5435/territorio_previene` | URL de la base. Acepta `postgresql://` y la convierte a `postgresql+psycopg://`. |
| `SECRET_KEY` | vacío | Clave HMAC para pseudonimizar consultas por dirección en la bitácora. No firma sesiones. |
| `DATA_ENCRYPTION_KEY` | vacío | Clave Fernet para cifrar columnas sensibles de hogares y de población. Sin ella, la carga de datos falla y los endpoints que descifran responden 503. |
| `ADMIN_USERNAME` | `admin` | Usuario administrador inicial. |
| `ADMIN_PASSWORD` | vacío | Clave del administrador inicial. Solo se usa al arrancar si ese usuario no existe. Cambiarla después en `.env` no modifica el usuario ya creado. |
| `SESSION_HOURS` | `8` | Duración de la sesión, en horas. |
| `TRUST_PROXY` | `false` | `true` solo detrás de un proxy de confianza. Usa `X-Real-IP` o `X-Forwarded-For` para la IP del cliente. |
| `TRUSTED_PROXY_HOPS` | `1` | Qué salto de `X-Forwarded-For` contar desde la derecha. |
| `CORS_ORIGINS` | vacío | Orígenes permitidos, separados por coma. Solo para desarrollo con el frontend en otro puerto. |
| `CAMPO_INGEST_TOKEN` | vacío | Token de servicio del nodo central, para `POST /api/campo/visitas` (cabecera `X-Campo-Token`). Vacío = ingesta apagada (503). |
| `MIN_PUBLIC_COUNT` | `5` | Umbral de la regla de privacidad de conteos. |
| `ADDRESS_SEARCH_LIMIT_PER_HOUR` | `20` | Consultas ciudadanas por dirección por hora y por IP. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` | ver `.env.example` | Las lee `docker-compose.yml`, no la API. Deben coincidir con `DATABASE_URL`. |

En `.env.example` aparecen variables que **`api/config.py` no lee**: `CAMPO_URL_API` (la usa el nodo central de campo), las `QVAC_*`, `OPEN_METEO_URL` y `VITE_API_URL`. Las pruebas usan `TEST_DATABASE_URL`.

Para generar los valores secretos:

```powershell
# SECRET_KEY y CAMPO_INGEST_TOKEN
.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"

# DATA_ENCRYPTION_KEY
.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

> **Advertencia: mantén estable `DATA_ENCRYPTION_KEY`.** Si cambia, los hogares que ya están guardados no se pueden descifrar. La API no lo detecta al arrancar: el chequeo de producción solo comprueba que la clave cifra y descifra con sí misma. Si necesitas cambiarla, usa una base nueva y carga de nuevo los datos. Recargar sobre la base existente no basta: la carga reemplaza los hogares que vengan en el CSV, pero no borra los demás, y esos siguen ilegibles.

## Crear el esquema y cargar datos

**Esquema.** Se crea al arrancar la API (`crear_esquema`). Activa PostGIS, crea las tablas que falten y aplica los ajustes idempotentes de `_migrar`. Ese ajuste añade las columnas `*_cifrado` a `poblacion_inmueble` y **elimina** las columnas en claro `menores_5`, `adultos_mayores` y `personas_discapacidad` de versiones anteriores, sin copiar sus valores a las columnas cifradas.

**Datos.** Carga los archivos de `data/processed` (o del directorio que indiques con `--dir`). Requiere `DATABASE_URL` y `DATA_ENCRYPTION_KEY` en `.env`.

```powershell
.venv\Scripts\python -m api.carga
.venv\Scripts\python -m api.carga --dir data\processed
```

La carga se hace en una sola transacción: si algo falla, se revierte. Imprime el número de filas por tabla. Es repetible.

| Archivo | Tabla(s) | Qué pasa al cargar |
|---|---|---|
| `zonas_amenaza.geojson` | `zonas`, `cauces` | Se vacían y se vuelven a cargar. Hay un polígono por zona y nivel (media y alta). |
| `inmuebles_limpios.csv` | `inmuebles`, `poblacion_inmueble` | Upsert por `id_inmueble`. `num_hogares` y `num_personas` quedan en claro; `menores_5`, `adultos_mayores` y `personas_discapacidad` se cifran. |
| `hogares_limpios.csv` | `hogares` | Upsert por `id_hogar`. Las columnas sensibles se cifran. |
| `eventos_limpios.csv`, `estaciones_zonas.csv`, `lluvia_horaria.csv` | `eventos`, `estaciones_zonas`, `lluvia_horaria` | Se vacían y se vuelven a cargar. |
| `costos_referencia.csv` | `costos` | Se reemplaza. Se busca en `--dir` y, si no está, en `data/raw`. |
| `resultados_riesgo.csv`, `plan_prevencion.csv` | `resultados_riesgo`, `plan_prevencion` | Solo si existen en el directorio. Al cargar resultados se borra la marca `resultados_desactualizados`. |

Cada carga agrega una fila en `versiones_datos`.

## Tablas

**Territorio**

| Tabla | Para qué sirve |
|---|---|
| `zonas` | Polígonos de zonas de amenaza, uno por zona y nivel (media o alta). |
| `cauces` | Geometrías de cauces. |
| `eventos` | Eventos históricos: fecha, tipo, zona, barrio y conteos de viviendas y personas afectadas. |
| `estaciones_zonas` | Estaciones de lluvia asociadas a una zona. |
| `lluvia_horaria` | Lluvia en mm por estación y hora. |

**Inmuebles y hogares**

| Tabla | Para qué sirve |
|---|---|
| `inmuebles` | Atributos físicos, de amenaza y de visita por inmueble. No incluye la composición de población. |
| `poblacion_inmueble` | Totales por inmueble (hogares y personas). Las columnas `menores_5_cifrado`, `adultos_mayores_cifrado` y `personas_discapacidad_cifrado` van cifradas. |
| `hogares` | Datos de cada hogar. Las columnas `*_cifrado` van cifradas (ver lista abajo). |

**Modelo y plan**

| Tabla | Para qué sirve |
|---|---|
| `resultados_riesgo` | Puntaje, nivel y variables principales de riesgo por inmueble (DR-001). |
| `plan_prevencion` | Medidas por orden y zona, con costo estimado (DR-002). |
| `costos` | Costos unitarios de referencia por intervención. |

**Campo**

| Tabla | Para qué sirve |
|---|---|
| `asignaciones` | Zona asignada a un técnico. Es única por par técnico y zona. |
| `visitas` | Versiones de visitas de campo (DR-004). Solo se agregan. Guarda la huella SHA-256 de la foto, nunca la foto. |
| `seguimiento` | Historial de estados por inmueble, con usuario, fecha y nota. |

**Seguridad**

| Tabla | Para qué sirve | Retención |
|---|---|---|
| `usuarios` | Usuario, hash de clave (Argon2), rol, si está activo y si aceptó el aviso. El nombre es único sin distinguir mayúsculas. | Sin purga. |
| `sesiones` | Sesiones. Guarda el hash SHA-256 del token; el token en claro solo va en la cookie. | Se borran al vencer. |
| `intentos_login` | Intentos fallidos de inicio de sesión, por usuario e IP. Alimenta el bloqueo de 15 minutos. | 1 día. |
| `bitacora` | Accesos y acciones sensibles: usuario, acción, objeto, IP y detalle (DR-005). | 365 días. |
| `consultas_direccion` | Consultas ciudadanas por IP. Alimenta el límite por hora. | 2 horas. |

**Parámetros y versiones**

| Tabla | Para qué sirve |
|---|---|
| `parametros` | Valores del modelo en JSON. También guarda la marca `resultados_desactualizados`. |
| `parametros_historial` | Valor anterior y valor nuevo de cada cambio en `PUT /api/admin/parametros`. |
| `versiones_datos` | Registro de cada carga: origen, usuario, conteos y archivos. |

**Columnas cifradas** (Fernet, con la clave `DATA_ENCRYPTION_KEY`):

- `hogares`: `num_personas`, `menores_5`, `adultos_mayores`, `personas_discapacidad`, `jefe_hogar_sexo`, `jefe_hogar_rango_edad`, `grupo_sisben`, `tenencia`, `canal_contacto_preferido` y `telefono_enmascarado`. Se guardan con el sufijo `_cifrado`.
- `poblacion_inmueble`: `menores_5_cifrado`, `adultos_mayores_cifrado` y `personas_discapacidad_cifrado`. `num_hogares` y `num_personas` quedan en claro porque alimentan los agregados públicos.

Las contraseñas y los tokens de sesión no se cifran: se guardan como hash.

**Purga.** Se ejecuta al arrancar la API, no de forma periódica. Borra las entradas de `bitacora` con más de 365 días, las consultas de `consultas_direccion` de más de 2 horas, las sesiones vencidas y los `intentos_login` de más de 1 día.

## Privacidad

- Un conteo menor que `MIN_PUBLIC_COUNT` (5 por defecto) se muestra como «menos de 5», incluido el cero. La regla está en un solo lugar: `api/privacidad.py`.
- Los endpoints públicos no devuelven coordenadas de inmuebles ni datos de hogares. Las coordenadas de eventos se redondean a 3 decimales (unos 100 m).
- La consulta ciudadana por dirección solo devuelve nivel y tipo de amenaza y recomendaciones. Su límite es `ADDRESS_SEARCH_LIMIT_PER_HOUR` por IP; al pasarlo responde 429 con `Retry-After`.
- La bitácora de esa consulta guarda el inmueble o barrio resuelto, la IP y una huella HMAC del texto normalizado. Nunca guarda el texto escrito.
- El técnico ve solo datos físicos en `GET /api/campo/mi-lista`, nunca población ni hogares.
- Las visitas guardan solo la huella de la foto.

## Ejecutar la API

Con la base ya levantada y `.env` configurado:

```powershell
.venv\Scripts\python -m uvicorn api.main:create_app --factory --host 127.0.0.1 --port 8000
```

La documentación interactiva queda en <http://127.0.0.1:8000/docs>. Cada endpoint indica en su descripción el rol que exige. La especificación OpenAPI está en `/openapi.json`.

Ejemplo de inicio de sesión y consulta autenticada (reemplaza `<CLAVE_ADMIN>` por la clave del administrador):

```powershell
$cuerpo = @{ username = "admin"; password = "<CLAVE_ADMIN>" } | ConvertTo-Json
$sesion = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/auth/login" `
    -ContentType "application/json" -Body $cuerpo -SessionVariable web

# Las peticiones POST, PUT, PATCH y DELETE con sesión exigen la cabecera X-CSRF-Token
$csrf = @{ "X-CSRF-Token" = $sesion.csrf_token }

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/admin/usuarios" -WebSession $web
```

Todo endpoint con rol exige que el usuario haya aceptado el aviso de privacidad (`POST /api/auth/aceptar-aviso`); si no, responde 403 con la cabecera `X-Aviso-Pendiente: 1`. `/api/auth/yo`, `/logout` y `/aceptar-aviso` quedan abiertos.

Las peticiones que cambian datos con sesión necesitan `X-CSRF-Token`. El login no lo exige, y `POST /api/campo/visitas` usa `X-Campo-Token` en lugar de sesión.

## Pruebas

Requiere el contenedor `db` levantado y la base `territorio_test` creada. Desde la raíz del repositorio:

```powershell
.venv\Scripts\python -m pytest -q
```

- Las pruebas de la API usan `TEST_DATABASE_URL` (por defecto `territorio_test` en el puerto 5435). Nunca usan `territorio_previene`.
- Si la base de pruebas no responde, las pruebas de la API se **omiten** (`skipped`), no fallan. Revisa el resumen final para no tomar una omisión por un resultado correcto.
- Las pruebas cargan `data/processed`, así que ese directorio debe existir.
- Pueden tardar varios minutos.

## Probar el servidor QVAC real

Atlas usa el servidor QVAC de la organización (`QVAC_BASE_URL`, `QVAC_API_KEY` y, si hace falta, `QVAC_CA_BUNDLE` en el `.env`; en producción la URL debe ser `https`). Para comprobar que responde y acepta tool calls, ejecuta a mano desde la raíz:

```powershell
.venv\Scripts\python scripts\probar_qvac.py
```

La sonda usa el mismo cliente que Atlas y solo envía preguntas sintéticas (ningún dato del proyecto). Prueba la lista de modelos, un chat simple, un chat con una herramienta de mentira (y la respuesta tras devolverle el resultado) y un chat sin `tools`. Imprime estado, modelo, latencia, `finish_reason` y el tipo de error, nunca la clave. Sale con código 0 solo si el chat simple y el de la herramienta funcionan.

## Endpoints

Roles: **público** = sin sesión. **Cualquiera con sesión** = cualquier usuario autenticado. Los métodos que cambian datos con sesión exigen `X-CSRF-Token`.

| Método | Ruta | Rol requerido | Notas |
|---|---|---|---|
| POST | `/api/auth/login` | público | 429 con `Retry-After` tras 5 fallos por usuario e IP, o 20 por usuario en 15 min. |
| POST | `/api/auth/logout` | cualquiera con sesión | Revoca la sesión. |
| GET | `/api/auth/yo` | cualquiera con sesión | Usuario de la sesión actual. |
| POST | `/api/auth/aceptar-aviso` | cualquiera con sesión | Registra la aceptación del aviso de privacidad. |
| GET | `/api/publico/zonas` | público | Agregados por zona; conteos menores se ocultan. |
| GET | `/api/publico/barrios` | público | Agregados por barrio; conteos menores se ocultan. |
| GET | `/api/publico/consulta?direccion=` | público | Límite por IP; 429 si se supera. |
| GET | `/api/capas/zonas.geojson` | público | Polígonos de zonas, sin conteos. |
| GET | `/api/capas/cauces.geojson` | público | Cauces. |
| GET | `/api/capas/eventos.geojson` | público | Eventos con coordenadas redondeadas. |
| GET | `/api/capas/inmuebles.geojson` | analista, administrador | Puntos con atributos físicos. |
| GET | `/api/zonas` | analista, administrador, tecnico | Listado de zonas de amenaza. |
| GET | `/api/inmuebles` | analista, administrador | Paginado: `limit` (1-500) y `offset`. |
| GET | `/api/inmuebles/{id_inmueble}` | analista, administrador | Atributos y coordenadas, con totales de población descifrados. No incluye datos de hogares. Queda en la bitácora. |
| GET | `/api/resultados` | analista, administrador | 409 si los resultados están desactualizados. |
| GET | `/api/plan` | analista, administrador | 409 si los resultados están desactualizados. |
| GET | `/api/inmuebles/{id_inmueble}/seguimiento` | analista, administrador, tecnico | Historial de seguimiento. |
| POST | `/api/inmuebles/{id_inmueble}/seguimiento` | analista, administrador, tecnico | Registra un estado (201). |
| GET | `/api/campo/mi-lista` | tecnico | Inmuebles de sus zonas asignadas; solo datos físicos. |
| POST | `/api/campo/visitas` | sin sesión; cabecera `X-Campo-Token` | Ingesta del nodo central, hasta 200 visitas por lote. 503 si `CAMPO_INGEST_TOKEN` está vacío. |
| GET | `/api/admin/asignaciones` | administrador | Zonas asignadas a cada técnico. |
| POST | `/api/admin/asignaciones` | administrador | Asigna una zona a un técnico (201). 409 si ya está asignada. |
| DELETE | `/api/admin/asignaciones/{id_asignacion}` | administrador | Quita una asignación (204). |
| POST | `/api/admin/datos` | administrador | Carga multipart de hasta 7 archivos CSV o GeoJSON, de 20 MB cada uno. Exige `Content-Length` y máximo 150 MB. Marca los resultados como desactualizados. |
| GET | `/api/admin/bitacora` | administrador | Paginado: `limit` (1-500) y `offset`. |
| GET | `/api/admin/parametros` | administrador | Parámetros del modelo. |
| PUT | `/api/admin/parametros` | administrador | Cambia parámetros y registra el historial. |
| GET | `/api/admin/usuarios` | administrador | Listado de usuarios. |
| POST | `/api/admin/usuarios` | administrador | Crea usuario (201). |
| PATCH | `/api/admin/usuarios/{id_usuario}` | administrador | Modifica usuario. |
