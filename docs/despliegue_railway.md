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
| `ENTORNO` | `prod` | Activa las validaciones de seguridad, cookie `Secure` y HSTS, y oculta `/docs`. |
| `PORT` | `8000` | Debe coincidir con el puerto del dominio público. |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` | Referencia a la base del proyecto (ajusta `Postgres` al nombre de tu servicio). |
| `SECRET_KEY` | cadena aleatoria de 32+ caracteres | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATA_ENCRYPTION_KEY` | clave Fernet | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `ADMIN_USERNAME` | `admin` (o el que prefieras) | Se crea al primer arranque si no existe. |
| `ADMIN_PASSWORD` | 12 o más caracteres | Solo se usa al crear el usuario; cambiarla después no modifica la clave guardada. |
| `TRUST_PROXY` | `true` | Railway pone la IP real en `X-Real-IP`; sin esto el límite de intentos vería la IP del proxy. |
| `TRUSTED_PROXY_HOPS` | `1` | Un proxy de confianza delante de la API. |
| `CORS_ORIGINS` | vacío | Misma origen: la interfaz y la API salen del mismo dominio. |
| `CAMPO_INGEST_TOKEN` | opcional, 32+ caracteres | Solo si el nodo central de campo enviará datos; vacío apaga la ingesta. |

Define `PORT=8000`, el mismo puerto al que apunta el dominio público (Settings > Networking del servicio).
Si no coinciden, el dominio responde 502. La API se niega a arrancar en `prod` con
secretos ausentes o débiles (ver `api/config.py`); el error aparece en los logs del despliegue.

## 3. Cargar los datos (una sola vez)

La imagen no incluye `data/`. Los datos se cargan por HTTPS desde el panel de administración
(`POST /api/admin/datos`): la API valida los archivos, corre la limpieza y carga la base en una sola
transacción. Así la base de datos nunca se expone a internet (CR-001).

> [!IMPORTANT]
> No actives la URL pública de Postgres (`DATABASE_PUBLIC_URL`, proxy TCP `*.proxy.rlwy.net`) para cargar
> datos. Si ya la activaste, elimínala en el servicio Postgres > Settings > Networking.

Mientras la interfaz no tenga la pantalla de carga, hazlo con `curl.exe` desde PowerShell, en la raíz del
repositorio. Envía los 7 archivos de `data/raw` en la misma carga, porque en producción no hay archivos
previos que completen los que falten:

```powershell
$dominio = "https://<dominio>"
$clave = Read-Host "Clave de ADMIN_PASSWORD" -AsSecureString
$plano = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($clave))
$sesion = @{ username = "admin"; password = $plano } | ConvertTo-Json -Compress |
  curl.exe -s -c cookies.txt -H "Content-Type: application/json" --data-binary "@-" "$dominio/api/auth/login" |
  ConvertFrom-Json
$plano = $null
$archivos = "inmuebles.csv","hogares.csv","eventos_historicos.csv","estaciones_lluvia.csv",
  "lluvia_horaria_sep2026.csv","costos_referencia.csv","zonas_amenaza.geojson"
$campos = $archivos | ForEach-Object { "-F"; "archivos=@data/raw/$_" }
curl.exe -s -b cookies.txt -H "X-CSRF-Token: $($sesion.csrf_token)" @campos "$dominio/api/admin/datos"
curl.exe -s -b cookies.txt -X POST -H "X-CSRF-Token: $($sesion.csrf_token)" "$dominio/api/auth/logout"
Remove-Item cookies.txt
```

Cambia `admin` si definiste otro `ADMIN_USERNAME`. La respuesta trae los conteos de la carga; un 422
indica el archivo y la columna con problemas. La carga es repetible: puedes volver a ejecutarla.

> [!NOTE]
> Antes de la primera carga, el administrador debe iniciar sesión en la web y aceptar el aviso de privacidad
> (NFR-016). Si no lo hizo, la carga responde 403 con "Debes aceptar el aviso de privacidad...".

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
- **En producción no se publican `/docs`, `/redoc` ni `/openapi.json`** (responden 404). Para consultar la
  documentación de la API, arráncala en local con `ENTORNO=dev`.
- La imagen pesa más de lo habitual por pandas, geopandas y pyproj (necesarios para la carga desde el
  panel de administración).
- Las imágenes de la interfaz pesan unos 1,7 MB en total ; conviene
  optimizarlas antes de la demostración final.
