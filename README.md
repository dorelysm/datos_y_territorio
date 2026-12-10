# Territorio Previene: interfaz web

SPA en React (Vite). La sirve la propia API (FastAPI), junto con los endpoints `/api/*`:
`npm run build` genera `dist/` y la API entrega ese `dist/` (si no existe, usa la raíz del repositorio).

- Producción: https://web-production-1faa9964.up.railway.app
- Arquitectura: [docs/arquitectura.md](docs/arquitectura.md)

## Cómo correrlo

Pensado para Windows con PowerShell. Todos los comandos se ejecutan en la raíz del repositorio.

### 1. Requisitos

- Python 3.14, Git y Docker Desktop (encendido).
- Node.js 20.19 o superior (22 recomendado) para compilar la interfaz.
- Solo para `campo/nucleo`: WSL con Ubuntu y Node 22 dentro de Ubuntu.

### 2. Entorno de Python

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

### 2b. Interfaz (React)

```powershell
npm ci           # solo la primera vez (o cuando cambie package-lock.json)
npm run build    # genera dist/, que sirve la API
```

Para desarrollar la interfaz con recarga en caliente: arranca la API (paso 6) y, en otra
terminal, `npm run dev` (http://localhost:5173; reenvía `/api` a http://127.0.0.1:8000).

### 3. Variables de entorno

```powershell
Copy-Item .env.example .env
```

Edita `.env` y completa, como mínimo:

- `DATABASE_URL`: ya viene apuntando al puerto 5435 del Docker local.
- `SECRET_KEY`: `.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"`
- `DATA_ENCRYPTION_KEY`: `.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
- `ADMIN_PASSWORD`: la clave del primer administrador (en producción, mínimo 12 caracteres).
- `CAMPO_INGEST_TOKEN` (opcional): solo si usarás la app de campo; vacío apaga la ingesta.

No subas `.env` al repositorio. Guarda `DATA_ENCRYPTION_KEY` y no la cambies: con otra
clave, los datos de hogares ya cargados no se pueden descifrar.

### 4. Base de datos (PostgreSQL + PostGIS)

```powershell
docker compose up -d db
```

### 5. Limpiar y cargar los datos

`data/processed/` no está en el repositorio; si no existe, genérala:

```powershell
.venv\Scripts\python -m pipeline.limpieza
.venv\Scripts\python -m api.carga
```

La carga se puede repetir sin duplicar datos.

### 6. Arrancar

```powershell
.venv\Scripts\python -m uvicorn api.main:create_app --factory --reload
```

- Interfaz (requiere `npm run build`): http://127.0.0.1:8000/
- API (Swagger): http://127.0.0.1:8000/docs

Al arrancar, si `ADMIN_PASSWORD` no está vacío y no existe un usuario con el nombre
`ADMIN_USERNAME` (por defecto `admin`, sin distinguir mayúsculas), la API crea ese usuario con
rol `administrador` y esa clave. Si el usuario ya existe no se toca: cambiar `ADMIN_PASSWORD`
después no modifica su clave. No hay registro público; el administrador crea las demás cuentas
con `POST /api/admin/usuarios`.

### 7. Pruebas

```powershell
.venv\Scripts\python -m pytest -q
```

Las pruebas usan la base `territorio_test` (la crea `docker/init-db.sh` al primer arranque del
contenedor) y tardan unos 5 minutos. Para `campo/nucleo` (ajusta la ruta a tu carpeta):

```powershell
wsl -d Ubuntu -e bash -lc "cd /mnt/c/RUTA/AL/REPOSITORIO/campo/nucleo && npm ci && npm test"
```

### 8. Problemas frecuentes

- **Puerto 5435 ocupado**: cambia `POSTGRES_PORT` y el puerto de `DATABASE_URL` y `TEST_DATABASE_URL` en `.env`, y ejecuta `docker compose up -d db` de nuevo.
- **No conecta a la base**: Docker Desktop está apagado o el contenedor no corre; revisa con `docker compose ps`.
- **Error 503 "problema de configuración"**: falta `DATA_ENCRYPTION_KEY` o no es la que se usó al cargar los datos.

Despliegue en Railway: [docs/despliegue_railway.md](docs/despliegue_railway.md).

Más detalle: [api/README.md](api/README.md) y [campo/nucleo/README.md](campo/nucleo/README.md).

## App de campo (Pear)

App de escritorio para registrar visitas sin conexión, con sincronización P2P. Tiene tres partes en `campo/`: `nucleo` (lógica compartida), `central` (nodo central) y `app` (la app del técnico).

### Requisitos

- WSL con Ubuntu y Node 22 instalado con nvm (`source ~/.nvm/nvm.sh`). Ejecuta `npm` con el Node de Ubuntu.
- Pear: `npm i -g pear`.

### Nodo central (`campo/central`)

Recibe las visitas de los técnicos y las envía a la API. Detalle completo en [campo/central/README.md](campo/central/README.md).

```bash
cd campo/central
npm install
export CAMPO_URL_API=http://127.0.0.1:8000      # https en producción
export CAMPO_INGEST_TOKEN=<mismo valor que en la API>
node index.js iniciar                           # una sola vez: crea la bóveda y el grupo
node index.js invitar --tecnico <usuario>       # imprime la invitación de un solo uso
node index.js servir                            # proceso de larga duración
node index.js estado                            # conteos de la ingesta
```

Variables opcionales: `CAMPO_DIR`, `CAMPO_FRASE`, `CAMPO_REFRESCO_MIN` (ver su README).

Lado API: define `CAMPO_INGEST_TOKEN` (32 caracteres o más) en el servicio web. Vacío, la ingesta queda apagada (503). Ver [api/README.md](api/README.md) y [docs/despliegue_railway.md](docs/despliegue_railway.md).

### App del técnico (`campo/app`)

Desarrollo, en WSL:

```bash
cd campo/app
npm install --ignore-scripts=true
npm run install:electron
npm start          # sin actualizaciones
npm test
```

Instalación por el técnico: la app se empaqueta con `npm run make` y se actualiza por el enlace `pear://` del campo `upgrade` de `campo/app/package.json`. La publicación (`pear stage`, `pear seed`) la hace una persona. Para el procedimiento de instalación y publicación, ver [campo/app/README.md](campo/app/README.md).

## Estructura

```
index.html              Solo contiene <app>
assets/
  css/styles.css
  js/
    main.jsx            Punto de entrada: decide qué layout mostrar
    layouts/            shell, login, home, admin (marcador), notFound
    components/         authForm, tiles, splash, splitText, StarBorder
    services/           api (login, logout y sesión contra /api/auth/*)
public/assets/images/   Imágenes (se copian tal cual a dist/assets/images)
dist/                   Salida de `npm run build` (no se versiona)
Dockerfile, railway.json   Despliegue en Railway (docs/despliegue_railway.md)
docs/diseno/            Logo y referencia de diseño
api/                    API FastAPI (api/README.md)
pipeline/               Limpieza de datos
campo/nucleo/           Lógica P2P compartida (registro de visitas, bóveda)
campo/central/          Nodo central: emparejamiento, ingesta a la API
campo/app/              App de campo (Electron + pear-runtime)
```

## Sesión

No hay registro público: el administrador crea las cuentas (`POST /api/admin/usuarios`).
La sesión es una cookie HttpOnly emitida por la API; el navegador no guarda datos
personales. El token CSRF vive solo en memoria.
