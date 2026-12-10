# Despliegue en Railway

Un solo servicio web (la API de FastAPI, que también sirve la interfaz compilada) más una base
PostgreSQL con PostGIS. Todo se construye con el `Dockerfile` de la raíz; `railway.json` fija el
healthcheck (`/api/salud`) y la política de reinicio.

## 1. Crear el proyecto

1. En Railway: **New Project > Deploy from GitHub repo** y elige este repositorio y la rama a desplegar.
   Railway detecta `railway.json` y construye con el `Dockerfile` (etapa Node para la interfaz, etapa
   Python para la API).
2. En el mismo proyecto: **New > Database > PostgreSQL** (plantilla oficial; la imagen incluye PostGIS).
   La API ejecuta `CREATE EXTENSION IF NOT EXISTS postgis` al arrancar y crea las tablas.
3. En el servicio web: **Settings > Networking > Generate Domain** para obtener la URL pública (HTTPS).

## 2. Variables del servicio web

| Variable | Valor | Notas |
|---|---|---|
| `ENTORNO` | `prod` | Activa las validaciones de seguridad, cookie `Secure` y HSTS. |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` | Referencia a la base del proyecto (ajusta `Postgres` al nombre de tu servicio). |
| `SECRET_KEY` | cadena aleatoria de 32+ caracteres | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATA_ENCRYPTION_KEY` | clave Fernet | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `ADMIN_USERNAME` | `admin` (o el que prefieras) | Se crea al primer arranque si no existe. |
| `ADMIN_PASSWORD` | 12 o más caracteres | Solo se usa al crear el usuario; cambiarla después no modifica la clave guardada. |
| `TRUST_PROXY` | `true` | Railway pone la IP real en `X-Real-IP`; sin esto el límite de intentos vería la IP del proxy. |
| `TRUSTED_PROXY_HOPS` | `1` | Un proxy de confianza delante de la API. |
| `CORS_ORIGINS` | vacío | Misma origen: la interfaz y la API salen del mismo dominio. |
| `CAMPO_INGEST_TOKEN` | opcional, 32+ caracteres | Solo si el nodo central de campo enviará datos; vacío apaga la ingesta. |

No definas `PORT`: Railway lo inyecta y el contenedor lo usa. La API se niega a arrancar en `prod` con
secretos ausentes o débiles (ver `api/config.py`); el error aparece en los logs del despliegue.

## 3. Cargar los datos (una sola vez)

La imagen no incluye `data/`. Los datos se cargan desde tu máquina contra la base de Railway:

1. En el servicio Postgres de Railway copia la **URL pública** (`DATABASE_PUBLIC_URL`, host `*.proxy.rlwy.net`).
2. En tu máquina, con `data/processed/` ya generado (`python -m pipeline.limpieza`), ejecuta con la URL
   y la **misma** `DATA_ENCRYPTION_KEY` del servicio web (en PowerShell):

```powershell
$env:DATABASE_URL = "<URL pública de Postgres>"
$env:DATA_ENCRYPTION_KEY = "<la misma clave del servicio web>"
.venv\Scripts\python -m api.carga
```

   En Git Bash: `DATABASE_URL=... DATA_ENCRYPTION_KEY=... .venv/Scripts/python -m api.carga`.
   La carga es repetible y transaccional. No pongas estos valores en `.env` si ese archivo apunta a tu base local.
3. Cierra la terminal o borra las variables al terminar.

Después, la carga también puede hacerse desde el panel de administración (`POST /api/admin/datos`). Esa
ruta usa pandas y geopandas, que sí están en la imagen; como `data/raw` no está en la imagen, en
producción hay que enviar todos los archivos requeridos en la misma carga.

## 4. Verificación

- [ ] El despliegue queda en verde (el healthcheck `/api/salud` responde 200).
- [ ] `https://<dominio>/api/salud` devuelve `{"estado":"ok"}`.
- [ ] `https://<dominio>/` muestra la pantalla de ingreso (no hay registro público).
- [ ] Iniciar sesión con `ADMIN_USERNAME` y `ADMIN_PASSWORD`; `GET /api/auth/yo` devuelve el usuario.
- [ ] Cabeceras de la respuesta de `/`: `Strict-Transport-Security`, `Content-Security-Policy`,
      `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`.
- [ ] Tras cargar los datos, `/api/publico/zonas` devuelve zonas.

## 5. Advertencias

- **Nunca subas `.env` al repositorio**; las variables viven solo en Railway. `.dockerignore` lo deja fuera de la imagen.
- **Mantén estable `DATA_ENCRYPTION_KEY`.** Si cambia, los hogares ya cargados no se pueden descifrar
  (ver `api/README.md`). Guárdala en un gestor de secretos aparte.
- **`/docs` y `/openapi.json` son públicos** (Swagger describe todos los endpoints, sin datos). Si no los
  quieres expuestos, hay que deshabilitarlos en la aplicación.
- La imagen pesa más de lo habitual por pandas, geopandas y pyproj (necesarios para la carga desde el
  panel de administración).
- Las imágenes de la interfaz pesan unos 1,7 MB en total (más 1,6 MB de una copia sin uso); conviene
  optimizarlas antes de la demostración final.
