# Imagen única: la API (FastAPI) sirve también la interfaz compilada. Pensada para Railway.

# --- Etapa 1: compila la interfaz (Vite) ---
FROM node:22-alpine AS interfaz
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY vite.config.js index.html ./
COPY assets ./assets
COPY public ./public
RUN npm run build

# --- Etapa 2: API en Python ---
FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY requirements-api.txt ./
RUN pip install -r requirements-api.txt

# Solo lo necesario: nada de data/, tests/, docs/, campo/ ni .env.
COPY api ./api
COPY pipeline ./pipeline
COPY --from=interfaz /web/dist ./dist

RUN useradd --system --no-create-home --uid 10001 app
USER app

EXPOSE 8000
# Forma shell para que ${PORT} (lo define Railway) se expanda; "exec" deja a uvicorn como proceso principal.
CMD exec uvicorn api.main:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}
