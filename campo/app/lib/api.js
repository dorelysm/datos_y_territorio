'use strict'
// Cliente de la API para la lista de visitas (FR-042). Corre en el proceso principal de Electron (Node):
// inicia sesión, descarga GET /api/campo/mi-lista y cierra la sesión. Ni la clave ni la cookie se guardan.

const URL_POR_DEFECTO = 'http://127.0.0.1:8000'
const TIEMPO_MS = 15000

class ErrorApi extends Error {}

/** Normaliza la URL base (solo http/https, sin ruta final). */
function normalizarUrl (texto) {
  let u
  try { u = new URL(String(texto || '').trim()) } catch { throw new ErrorApi('La dirección de la API no es válida.') }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') throw new ErrorApi('La dirección de la API debe empezar por http:// o https://.')
  return u.origin
}

function cookiesDe (res) {
  const lista = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : []
  return lista.map((c) => c.split(';')[0].trim()).filter(Boolean)
}

async function detalleDe (res) {
  try {
    const j = await res.json()
    return typeof j.detail === 'string' ? j.detail : null
  } catch { return null }
}

function errorHttp (res, detalle) {
  if (res.status === 401) return new ErrorApi(detalle || 'Usuario o clave incorrectos.')
  if (res.status === 429) return new ErrorApi(detalle || 'Demasiados intentos. Espera unos minutos.')
  // El proceso principal de Electron usa fetch de Node: no hay CORS, así que se lee la cabecera; el texto del detalle es respaldo.
  if (res.status === 403 && (res.headers.get('X-Aviso-Pendiente') || /aviso de privacidad/i.test(detalle || ''))) {
    return new ErrorApi('Acepta el aviso de privacidad una vez en la aplicación web (con tu usuario de técnico) y vuelve a sincronizar.')
  }
  if (res.status === 403) return new ErrorApi(detalle || 'Tu usuario no tiene permiso para descargar la lista (¿es técnico?).')
  return new ErrorApi(detalle || `La API respondió con el código ${res.status}.`)
}

/**
 * Inicia sesión, descarga la lista y cierra la sesión.
 * @returns {Promise<{tecnico: string, inmuebles: object[], listas: object}>}
 */
async function descargarLista ({ urlApi, usuario, clave, fetch: f = globalThis.fetch, tiempoMs = TIEMPO_MS }) {
  const base = normalizarUrl(urlApi || URL_POR_DEFECTO)
  if (!usuario || !clave) throw new ErrorApi('Escribe tu usuario y tu clave.')
  const pedir = async (ruta, opciones = {}) => {
    try {
      return await f(base + ruta, { ...opciones, signal: AbortSignal.timeout(tiempoMs), redirect: 'error' })
    } catch {
      throw new ErrorApi('No se pudo conectar con la API. Revisa la dirección y la conexión.')
    }
  }
  const login = await pedir('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ username: usuario, password: clave })
  })
  if (!login.ok) throw errorHttp(login, await detalleDe(login))
  const cookie = cookiesDe(login).join('; ')
  const sesion = await login.json().catch(() => ({}))
  const csrf = sesion.csrf_token
  if (!cookie || !csrf) throw new ErrorApi('La API no devolvió una sesión válida.')
  const cabeceras = { Cookie: cookie, 'X-CSRF-Token': csrf, Accept: 'application/json' }
  try {
    const r = await pedir('/api/campo/mi-lista', { headers: cabeceras })
    if (!r.ok) throw errorHttp(r, await detalleDe(r))
    const datos = await r.json().catch(() => null)
    if (!datos || !Array.isArray(datos.inmuebles) || !datos.listas) throw new ErrorApi('La respuesta de la API no tiene el formato esperado.')
    return { tecnico: sesion.usuario && sesion.usuario.username ? String(sesion.usuario.username) : '', inmuebles: datos.inmuebles, listas: datos.listas }
  } finally {
    try { await pedir('/api/auth/logout', { method: 'POST', headers: cabeceras }) } catch {} // la lista ya está; cerrar es de cortesía
  }
}

module.exports = { descargarLista, normalizarUrl, ErrorApi, URL_POR_DEFECTO }
