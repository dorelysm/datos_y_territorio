'use strict'
// Configuración solo desde variables de entorno. El token y la frase nunca se imprimen.
const path = require('path')

const ANFITRIONES_LOCALES = new Set(['127.0.0.1', 'localhost', '::1', '[::1]'])

/** Valida la URL base de la API: https, salvo en 127.0.0.1/localhost (pruebas y desarrollo). */
function validarUrlApi (texto) {
  let u
  try { u = new URL(texto) } catch { throw new Error('CAMPO_URL_API no es una URL válida.') }
  const local = ANFITRIONES_LOCALES.has(u.hostname)
  if (u.protocol !== 'https:' && !(u.protocol === 'http:' && local)) {
    throw new Error('CAMPO_URL_API debe usar https (http solo se admite hacia 127.0.0.1 o localhost).')
  }
  if (u.username || u.password) throw new Error('CAMPO_URL_API no debe incluir usuario ni contraseña.')
  return u.origin + u.pathname.replace(/\/+$/, '')
}

/**
 * @param {object} [env]
 * @param {{requerirApi?: boolean}} [o] requerirApi: exige CAMPO_URL_API y CAMPO_INGEST_TOKEN (comando `servir`)
 * @returns {{dir: string, urlApi: string|null, refrescoMin: number, frase: string|undefined, token: string|undefined}}
 *   `token` y `frase` no son enumerables: no salen en console.log(config) ni en JSON.
 */
function leerConfig (env = process.env, o = {}) {
  const dir = path.resolve(env.CAMPO_DIR || './datos-central')
  const refresco = env.CAMPO_REFRESCO_MIN === undefined || env.CAMPO_REFRESCO_MIN === '' ? 60 : Number(env.CAMPO_REFRESCO_MIN)
  if (!Number.isFinite(refresco) || refresco < 1) throw new Error('CAMPO_REFRESCO_MIN debe ser un número de minutos mayor o igual a 1.')
  let urlApi = null
  if (env.CAMPO_URL_API) urlApi = validarUrlApi(env.CAMPO_URL_API)
  else if (o.requerirApi) throw new Error('Falta CAMPO_URL_API (por ejemplo https://api.ejemplo.org).')
  if (o.requerirApi && !env.CAMPO_INGEST_TOKEN) throw new Error('Falta CAMPO_INGEST_TOKEN (token de servicio de la API).')
  const cfg = { dir, urlApi, refrescoMin: refresco }
  Object.defineProperty(cfg, 'token', { value: env.CAMPO_INGEST_TOKEN || undefined, enumerable: false })
  Object.defineProperty(cfg, 'frase', { value: env.CAMPO_FRASE || undefined, enumerable: false, writable: true })
  return cfg
}

/** Lee un texto sin eco desde la terminal. Falla si no hay TTY. */
function pedirSecreto (pregunta) {
  return new Promise((resolve, reject) => {
    const entrada = process.stdin
    if (!entrada.isTTY) return reject(new Error('Falta CAMPO_FRASE y no hay una terminal interactiva para pedirla.'))
    process.stderr.write(pregunta)
    let texto = ''
    const fin = (valor, error) => {
      entrada.setRawMode(false)
      entrada.pause()
      entrada.removeListener('data', alDato)
      process.stderr.write('\n')
      if (error) reject(error); else resolve(valor)
    }
    const alDato = (trozo) => {
      for (const c of String(trozo)) {
        if (c === '\r' || c === '\n' || c === '\u0004') return fin(texto)
        if (c === '\u0003') return fin(null, new Error('Cancelado.'))
        if (c === '\u007f' || c === '\b') texto = texto.slice(0, -1)
        else texto += c
      }
    }
    entrada.setRawMode(true)
    entrada.setEncoding('utf8')
    entrada.resume()
    entrada.on('data', alDato)
  })
}

/** Devuelve la frase de la bóveda: CAMPO_FRASE o, si falta, la pide en la terminal sin eco. */
async function obtenerFrase (cfg, { confirmar = false } = {}) {
  if (cfg.frase) return cfg.frase
  const f = await pedirSecreto('Frase de paso de la bóveda: ')
  if (confirmar && f !== await pedirSecreto('Repita la frase de paso: ')) throw new Error('Las frases no coinciden.')
  cfg.frase = f
  return f
}

module.exports = { leerConfig, validarUrlApi, obtenerFrase, pedirSecreto }
