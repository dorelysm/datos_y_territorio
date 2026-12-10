# Revisión de arquitectura y restricciones (TC-012)

**Fecha:** 2026-12-10. **Issue:** #46 (T-50). **Verifica:** CR-001 a CR-005. El diagrama de la arquitectura está en [arquitectura.md](arquitectura.md).

## Alcance

- `origin/main` (0bfbee2) y las ramas con PR abierto: `f5/railway` (#75), `f8/nodo-central` (#73) y `f8/app-campo` (#74).
- Se revisaron `docs/srs/requirements.yaml`, `.env.example`, `Dockerfile`, `railway.json`, `.dockerignore`, `api/` y los archivos versionados (`git ls-files`).
- Lo de `f5/railway` se revisó en el repositorio, no en un despliegue real.

## Restricciones

| ID | Veredicto | Evidencia |
|---|---|---|
| CR-001 Railway, un servicio web | Cumple con PR pendiente | En `f5/railway`: `Dockerfile` de dos etapas (Vite y luego FastAPI, usuario sin privilegios, `${PORT:-8000}`), `railway.json` con `healthcheckPath=/api/salud`, `api/main.py:141` (salud con `SELECT 1`) y `TRUST_PROXY` en `docs/despliegue_railway.md:26`. Falta comprobar en vivo que la base no tenga dominio público. |
| CR-002 Inferencia solo en QVAC | No verificable aún | `.env.example` apunta al servidor de la organización con `QVAC_MODEL=qwen4-mtp`. Buscar `openai`, `anthropic`, `openrouter` y `gemini` en el código y las dependencias de las 4 ramas no da resultados (solo un comentario dice "compatible con OpenAI"). Todavía no existe código del asistente (F6), y `api/config.py` aún no lee las variables `QVAC_*`. |
| CR-003 Tecnologías | Cumple en parte | `requirements.txt` trae pandas, geopandas, FastAPI, SQLAlchemy y GeoAlchemy2 (licencias libres), y la base es PostGIS. Pear está en `campo/`. Faltan `statsmodels` (F1), Leaflet (F4) y el cliente QVAC (F6). No se revisaron las licencias de las dependencias de `campo/`. |
| CR-004 Solo datos sintéticos o abiertos | Cumple | Solo están versionados los 10 archivos de `data/raw/`. `data/raw/README.md:5` los declara 100 % sintéticos, y los teléfonos de `hogares.csv` están enmascarados. `data/processed/` está en `.gitignore`. |
| CR-005 Secretos fuera del repo | Cumple | `.gitignore` excluye `.env`, `.env.*`, `*.pem`, `*.key` y `secrets/`, salvo `.env.example`, que tiene `QVAC_API_KEY=` vacío. No hay `.env` ni claves en el historial (`git log --all`; tampoco aparece un valor de `QVAC_API_KEY`). El código no tiene contraseñas literales, solo valores de prueba en `tests/`. En `f5/railway`, `.dockerignore` excluye `.env*`, `data`, `docs`, `tests` y `campo`. En producción, `api/config.py:75-92` rechaza secretos vacíos o débiles y la clave de desarrollo de la base. |

## Hallazgos

### Alta

1. **El diseño del asistente aún no está en el código.** Las herramientas de `idea.md` §9 deben cumplir cuatro reglas:
   - el prompt solo recibe agregados por zona;
   - `explicar_inmueble` nunca incluye columnas de hogares descifradas;
   - el modelo solo se llama en `QVAC_BASE_URL`;
   - si QVAC cae, hay una respuesta sin IA.

   **Corrección:** crear un único módulo `api/asistente/` con una lista blanca de campos y una prueba que falle si aparece un campo de hogar. Cerrar F6 antes de la demo.
2. **`docs/despliegue_railway.md:38` (PR #75) indica cargar los datos con `DATABASE_PUBLIC_URL`** (`*.proxy.rlwy.net`). Eso expone la base a internet, en contra de CR-001. **Corrección:** cargar con `railway run` o desde el panel de administración (`POST /api/admin/datos`), y desactivar el proxy TCP si se llegó a activar.

### Media

3. **Una sola clave Fernet, sin rotación.** `api/seguridad.py:48` usa `Fernet`, no `MultiFernet`. Si se pierde `DATA_ENCRYPTION_KEY`, los datos de hogares cifrados quedan irrecuperables. **Corrección:** guardar la clave en las variables de Railway y en un respaldo aparte; considerar `MultiFernet`.
4. **Un fallo corto de la base puede dejar el servicio detenido.** El healthcheck devuelve 503 si cae la base, y `railway.json` (PR #75) reinicia solo 3 veces (`restartPolicyMaxRetries: 3`). **Corrección:** subir los reintentos o usar `ALWAYS`. El servicio web también es un punto único de falla, porque tiene una sola réplica.
5. **Faltan el modelo (F1), el plan (F2), el mapa (F4), el asistente (F6) y las alertas (F7).** El asistente y el recálculo tras las visitas dependen de ellos. Es el mayor riesgo para la demo.
6. **El nodo central usa un único token de servicio** (`api/rutas/campo.py:233-235`). La comparación con `hmac.compare_digest` es correcta, pero si el token se filtra permite inyectar visitas falsas. **Corrección:** rotarlo cuando sea necesario. En producción ya se exigen 32 caracteres o más (`api/config.py:89`).

### Baja

7. `QVAC_BASE_URL` apunta a una IP sin dominio. Si se usa HTTPS con certificado propio, hay que configurar la verificación del certificado en el cliente.
8. `Dockerfile` usa `python:3.14-slim`. La imagen se construyó en local, pero hay que confirmar el primer build en Railway.
9. El acoplamiento es aceptable. `pipeline/` se importa de forma perezosa solo en `api/rutas/datos.py:52`, y `campo/` habla con la API únicamente por HTTP con token.

## Pendiente para cerrar la revisión

- Fusionar #75, desplegar y confirmar en Railway que el servicio tiene dominio público y la base es privada (CR-001). Comprobar `/api/salud` y las cabeceras HSTS y CSP.
- Implementar F6 y verificar CR-002:
  - `QVAC_MODEL` aparece en `/v1/models`;
  - la prueba de "sin datos de hogares" pasa;
  - una búsqueda final no encuentra proveedores de IA en la nube.
- Después de fusionar #73 y #74, repetir la búsqueda de proveedores y revisar las licencias de las dependencias de `campo/` (Electron, Pear) para CR-003.
