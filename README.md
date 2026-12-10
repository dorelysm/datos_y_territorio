# Territorio Previene: interfaz web

<<<<<<< HEAD
SPA en React (Vite) con un servidor en Node. Requiere Node.js 20.19 o superior.

```bash
npm install    # solo la primera vez
npm start      # compila y levanta el servidor
```

Para agregar componentes de React Bits:

```bash
npx shadcn@latest add @react-bits/StarBorder-JS-CSS
=======
SPA en HTML, CSS y JavaScript sin dependencias ni paso de compilación. La sirve la
propia API (FastAPI), junto con los endpoints `/api/*`.

## Cómo correrlo

Pensado para Windows con PowerShell. Todos los comandos se ejecutan en la raíz del repositorio.

### 1. Requisitos

- Python 3.14, Git y Docker Desktop (encendido).
- Solo para `campo/nucleo`: WSL con Ubuntu y Node 22 dentro de Ubuntu.

### 2. Entorno de Python

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
>>>>>>> d17465e50b15dd2713186b628cc8199e1be2604c
```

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

- Interfaz: http://127.0.0.1:8000/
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

Más detalle: [api/README.md](api/README.md) y [campo/nucleo/README.md](campo/nucleo/README.md).

## Estructura

```
index.html              Solo contiene <app>
assets/
  css/styles.css
  images/               Imágenes
  js/
<<<<<<< HEAD
    main.jsx            Rutas: decide qué layout mostrar
    layouts/            shell, register, login, home, admin, notFound
    components/         authForm, tiles, splash, splitText, StarBorder
    services/           api (servidor), storage (navegador)
=======
    main.js             Rutas: decide qué layout mostrar
    layouts/            shell, login, home, notFound
    components/         authForm, tiles, splitText
    services/           api (login, logout y sesión contra /api/auth/*)
docs/diseno/            Logo y referencia de diseño
>>>>>>> d17465e50b15dd2713186b628cc8199e1be2604c
```

## Sesión

No hay registro público: el administrador crea las cuentas (`POST /api/admin/usuarios`).
La sesión es una cookie HttpOnly emitida por la API; el navegador no guarda datos
personales. El token CSRF vive solo en memoria.
