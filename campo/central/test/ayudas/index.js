'use strict'
const http = require('http')
const crypto = require('crypto')
const { crearRegistro } = require('nucleo-campo')

const TOKEN = 'token-de-prueba-' + crypto.randomBytes(8).toString('hex')

const LISTAS = {
  material_predominante: ['mampostería', 'madera', 'concreto'],
  estado_estructural: ['bueno', 'regular', 'malo'],
  tipo_ocupacion: ['vivienda', 'comercio']
}

// JPEG mínimo (solo la cabecera importa para el esquema), longitud múltiplo de 3 para base64 sin relleno.
const FOTO = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0, 16, 0x4a, 0x46, 0x49, 0x46, 0, 1]).toString('base64')

function visita (extra = {}) {
  return {
    id_visita: crypto.randomUUID(),
    version: 1,
    id_inmueble: 'INM-00001',
    tecnico: 'tecnico1',
    fecha_hora: '2026-12-01T10:00:00Z',
    latitud: 4.65,
    longitud: -74.1,
    material_predominante: 'madera',
    estado_estructural: 'regular',
    tipo_ocupacion: 'vivienda',
    estado_seguimiento: 'visitado',
    observaciones: 'Grietas en el muro norte.',
    ...extra
  }
}

const dormir = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function esperar (fn, ms = 20000) {
  const fin = Date.now() + ms
  while (Date.now() < fin) {
    try { if (await fn()) return true } catch {}
    await dormir(100)
  }
  return false
}

/** Registro raíz de un solo escritor (suficiente para probar la ingesta). */
async function registroLocal (t) {
  const r = await crearRegistro({ almacen: await t.tmp(), encryptionKey: crypto.randomBytes(32), listas: LISTAS, ackInterval: 300 })
  t.teardown(() => r.cerrar())
  return r
}

function geojson (nombre, props = { id_zona: 'Z1' }, meta = {}) {
  return {
    type: 'FeatureCollection', name: nombre,
    metadata: { fuente: 'Fuente de prueba', fecha: '2026-12-01', licencia: 'Licencia de prueba', nivel_agregacion: nombre, ...meta },
    features: [{ type: 'Feature', properties: props, geometry: { type: 'Point', coordinates: [-74.1, 4.65] } }]
  }
}

/**
 * API falsa con node:http.
 *  - `solicitudes`: lista de { cabeceras, cuerpo } de POST /api/campo/visitas
 *  - `guion`: cola de respuestas forzadas: número (estado HTTP), 'cortar' (cierra el socket) o función (lote) => objeto
 *  - `capas`: { zonas, cauces, eventos } objetos GeoJSON servidos en /api/capas/<n>.geojson
 */
async function apiFalsa (t, { token = TOKEN } = {}) {
  const api = { solicitudes: [], guion: [], vistas: new Set(), rechazar: new Set(), capas: {
    zonas: geojson('zonas'), cauces: geojson('cauces', { id_zona: 'Z1', nombre_zona: 'Quebrada' }), eventos: geojson('eventos', { id_evento: 'E1' })
  } }
  const servidor = http.createServer((req, res) => {
    const partes = []
    req.on('data', (c) => partes.push(c))
    req.on('end', () => {
      const m = /^\/api\/capas\/(\w+)\.geojson$/.exec(req.url)
      if (req.method === 'GET' && m && api.capas[m[1]]) {
        res.writeHead(200, { 'content-type': 'application/geo+json' })
        return res.end(JSON.stringify(api.capas[m[1]]))
      }
      if (req.method !== 'POST' || req.url !== '/api/campo/visitas') { res.writeHead(404); return res.end() }
      const cuerpo = JSON.parse(Buffer.concat(partes).toString() || '{}')
      api.solicitudes.push({ cabeceras: req.headers, cuerpo })
      const forzado = api.guion.shift()
      if (forzado === 'cortar') return req.socket.destroy()
      if (typeof forzado === 'number') { res.writeHead(forzado, { 'content-type': 'application/json' }); return res.end('{"detail":"x"}') }
      if (req.headers['x-campo-token'] !== token) { res.writeHead(401, { 'content-type': 'application/json' }); return res.end('{"detail":"Token de campo no válido."}') }
      const resultados = cuerpo.visitas.map((v) => {
        const k = `${v.id_visita}/${v.version}`
        if (api.rechazar.has(v.id_visita)) return { id_visita: v.id_visita, version: v.version, estado: 'rechazada', motivo: 'id_inmueble: inmueble desconocido.' }
        const dup = api.vistas.has(k)
        api.vistas.add(k)
        return { id_visita: v.id_visita, version: v.version, estado: dup ? 'duplicada' : 'aceptada', motivo: null }
      })
      const cuenta = (e) => resultados.filter((r) => r.estado === e).length
      res.writeHead(200, { 'content-type': 'application/json' })
      res.end(JSON.stringify({ aceptadas: cuenta('aceptada'), duplicadas: cuenta('duplicada'), rechazadas: cuenta('rechazada'), resultados }))
    })
  })
  await new Promise((r) => servidor.listen(0, '127.0.0.1', r))
  api.url = `http://127.0.0.1:${servidor.address().port}`
  api.cerrar = () => new Promise((r) => { servidor.closeAllConnections?.(); servidor.close(r) })
  t.teardown(() => api.cerrar())
  return api
}

/** Captura las líneas de bitácora del nodo (formato de log.js) emitidas por console.* durante ; el resto (TAP) pasa. */
async function capturarConsola (fn) {
  const lineas = []
  const originales = {}
  const RE = /^\d{4}-\d{2}-\d{2}T[\d:.]+Z \[(info|aviso|error)\] /
  for (const n of ['log', 'info', 'warn', 'error']) {
    originales[n] = console[n]
    console[n] = (...a) => {
      const texto = a.map(String).join(' ')
      if (RE.test(texto)) lineas.push(texto); else originales[n](...a)
    }
  }
  try { await fn() } finally { Object.assign(console, originales) }
  return lineas
}

/** Bitácora que acumula líneas (para pruebas que no tocan console). */
function logMemoria () {
  const lineas = []
  const f = (n) => (m) => lineas.push(`[${n}] ${m}`)
  return { lineas, info: f('info'), aviso: f('aviso'), error: f('error') }
}

module.exports = { TOKEN, LISTAS, FOTO, visita, dormir, esperar, registroLocal, apiFalsa, geojson, capturarConsola, logMemoria }
