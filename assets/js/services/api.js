// Comunicación con la API (misma origen). La sesión vive en una cookie HttpOnly;
// el token CSRF solo se guarda en memoria y se envía en las peticiones que modifican datos.
let csrfToken = null;

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

const SIN_AVISO = ["/api/auth/login", "/api/auth/yo"];

async function pedir(method, url, data, signal) {
  const headers = { Accept: "application/json" };
  if (data !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;

  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      credentials: "same-origin",
      signal,
      body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch (problem) {
    if (problem?.name === "AbortError") throw problem;
    throw new ApiError("No hay conexión con el servidor. Intenta de nuevo.", 0);
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    let message;
    if (response.status === 429) {
      const wait = Math.ceil(Number(response.headers.get("Retry-After")) / 60);
      message = typeof body.detail === "string" ? body.detail : "Demasiados intentos. Espera un momento.";
      if (wait > 0) message += ` (reintenta en ${wait} min)`;
    } else if (response.status === 401) {
      message = typeof body.detail === "string" ? body.detail : "Tu sesión terminó. Ingresa de nuevo.";
    } else if (response.status === 403) {
      message = typeof body.detail === "string" ? body.detail : "No tienes permiso para esta acción.";
    } else if (response.status === 422) {
      message = typeof body.detail === "string" ? body.detail : "Revisa los datos ingresados.";
    } else {
      message = typeof body.detail === "string" ? body.detail : "Ocurrió un error. Intenta de nuevo.";
    }
    if (response.status === 401 && !SIN_AVISO.includes(url)) {
      csrfToken = null;
      window.dispatchEvent(new CustomEvent("sesion-expirada"));
    }
    throw new ApiError(message, response.status);
  }
  return body;
}

function guardar(sesion) {
  csrfToken = sesion.csrf_token;
  return sesion.usuario;
}

export async function login({ username, password }) {
  return guardar(await pedir("POST", "/api/auth/login", { username, password }));
}

// Devuelve el usuario de la sesión actual o null si no hay sesión.
export async function yo() {
  try {
    return guardar(await pedir("GET", "/api/auth/yo"));
  } catch (problem) {
    if (problem.status === 401) {
      csrfToken = null;
      return null;
    }
    throw problem;
  }
}

export async function logout() {
  try {
    await pedir("POST", "/api/auth/logout");
  } finally {
    csrfToken = null;
  }
}

export const aceptarAviso = () => pedir("POST", "/api/auth/aceptar-aviso");

// Capas GeoJSON del mapa. Las zonas y los cauces son públicas; los inmuebles exigen analista o administrador.
export const obtenerZonas = (signal) => pedir("GET", "/api/capas/zonas.geojson", undefined, signal);
export const obtenerCauces = (signal) => pedir("GET", "/api/capas/cauces.geojson", undefined, signal);
export const obtenerEventos = (signal) => pedir("GET", "/api/capas/eventos.geojson", undefined, signal);
export const obtenerInmuebles = (signal) => pedir("GET", "/api/capas/inmuebles.geojson", undefined, signal);
// Riesgo medio por zona (componentes 0 a 100, puntaje y conteo por nivel): analista o administrador.
export const obtenerRiesgoZonas = (signal) => pedir("GET", "/api/riesgo/zonas", undefined, signal);
// Pesos w1/w2 y umbrales de nivel de la última corrida del modelo: analista o administrador.
export const obtenerModeloRiesgo = (signal) => pedir("GET", "/api/riesgo/modelo", undefined, signal);

// Vista ciudadana (sin sesión): agregados con conteos ocultos y consulta por dirección.
// Un 429 llega como ApiError con el texto de `detail` del servidor (ver `pedir`).
export const obtenerPublicoZonas = (signal) => pedir("GET", "/api/publico/zonas", undefined, signal);
export const consultarDireccion = (direccion, signal) =>
  pedir("GET", `/api/publico/consulta?direccion=${encodeURIComponent(direccion)}`, undefined, signal);
export const obtenerPublicoBarrios = (signal) => pedir("GET", "/api/publico/barrios", undefined, signal);

// Cuentas de personas naturales (rol ciudadano) y alertas simuladas (solo dentro de la aplicación).
export const registrarCiudadano = (datos) => pedir("POST", "/api/auth/registro", datos);
export const obtenerPerfilCiudadano = (signal) => pedir("GET", "/api/ciudadano/perfil", undefined, signal);
export const guardarPerfilCiudadano = (datos) => pedir("PUT", "/api/ciudadano/perfil", datos);
export const obtenerNotificaciones = (signal) => pedir("GET", "/api/ciudadano/notificaciones", undefined, signal);
export const marcarNotificacionLeida = (id) => pedir("POST", `/api/ciudadano/notificaciones/${id}/leida`);
export const simularAlerta = (datos) => pedir("POST", "/api/admin/simular-alerta", datos);

// Administración de usuarios (solo administrador)
export const listarUsuarios = (signal) => pedir("GET", "/api/admin/usuarios", undefined, signal);
export const crearUsuario = (datos) => pedir("POST", "/api/admin/usuarios", datos);
export const modificarUsuario = (id, cambios) => pedir("PATCH", `/api/admin/usuarios/${id}`, cambios);

// Lista priorizada, ficha del inmueble y plan (analista o administrador). Nunca incluyen datos de hogares.
// `filtros`: { localidad, barrio, id_zona, tipo_amenaza, nivel_riesgo, q, orden, limit, offset }; los vacíos se omiten.
export function listarInmuebles(filtros, signal) {
  const params = new URLSearchParams();
  for (const [clave, valor] of Object.entries(filtros ?? {})) {
    if (valor !== undefined && valor !== null && valor !== "") params.set(clave, String(valor));
  }
  return pedir("GET", `/api/inmuebles?${params}`, undefined, signal);
}
export const obtenerFiltrosInmuebles = (signal) => pedir("GET", "/api/inmuebles/filtros", undefined, signal);
export const obtenerInmueble = (id, signal) => pedir("GET", `/api/inmuebles/${encodeURIComponent(id)}`, undefined, signal);
export const obtenerSeguimiento = (id, signal) =>
  pedir("GET", `/api/inmuebles/${encodeURIComponent(id)}/seguimiento`, undefined, signal);
export const obtenerResumenPlan = (signal) => pedir("GET", "/api/plan/resumen", undefined, signal);
export const obtenerPlan = (signal) => pedir("GET", "/api/plan", undefined, signal);
// Atlas (analista y administrador): pregunta en lenguaje natural; responde con QVAC y las herramientas usadas.
export const preguntarAtlas = (pregunta) => pedir("POST", "/api/asistente/preguntar", { pregunta });
