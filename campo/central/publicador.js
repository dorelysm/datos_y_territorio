'use strict'
// Hyperdrive de solo lectura (para los demás) con las capas públicas de la API.
// Solo se publican respuestas de endpoints públicos (sin sesión); nunca inmuebles ni datos de hogares.
// TODO: publicar también plan.csv (plan de prevención) cuando la API lo exponga como endpoint público.
const Corestore = require('corestore')
const Hyperdrive = require('hyperdrive')
const Hyperswarm = require('hyperswarm')
const b4a = require('b4a')

const CAPAS = [
  { nombre: 'zonas', ruta: '/api/capas/zonas.geojson', archivo: '/zonas.geojson' },
  { nombre: 'cauces', ruta: '/api/capas/cauces.geojson', archivo: '/cauces.geojson' },
  { nombre: 'eventos', ruta: '/api/capas/eventos.geojson', archivo: '/eventos.geojson' }
]
const MAX_BYTES = 50 * 1024 * 1024
const TIEMPO_MS = 60000
// Nombres de propiedad que delatan datos de hogares o de inmuebles: si aparecen, la capa NO se publica.
const PROHIBIDAS = /(hogar|menores|adultos_mayores|discapacidad|sisben|tenencia|telefono|jefe|canal_contacto|cifrado|inmueble|acepta_notificaciones)/i

/** Devuelve la lista de propiedades prohibidas halladas en una colección GeoJSON (vacía si está limpia). */
function propiedadesProhibidas (coleccion) {
  const halladas = new Set()
  for (const f of coleccion.features || []) {
    for (const k of Object.keys((f && f.properties) || {})) if (PROHIBIDAS.test(k)) halladas.add(k)
  }
  return [...halladas]
}

class Publicador {
  /**
   * @param {object} o
   * @param {string} o.dir carpeta del Corestore de la unidad
   * @param {string} o.urlApi
   * @param {number} [o.refrescoMs] cada cuánto se consulta la API (por defecto 60 min)
   * @param {Array} [o.bootstrapDht] nodos DHT (pruebas)
   */
  constructor (o) {
    this.dir = o.dir
    this.urlApi = o.urlApi
    this.log = o.log
    this.fetch = o.fetch || globalThis.fetch
    this.refrescoMs = o.refrescoMs ?? 60 * 60 * 1000
    this.bootstrapDht = o.bootstrapDht
    this._timer = null
    this._cerrado = false
    this.ultimaRevision = null
  }

  async abrir () {
    this.store = new Corestore(this.dir)
    this.drive = new Hyperdrive(this.store)
    await this.drive.ready()
    this.swarm = new Hyperswarm({ bootstrap: this.bootstrapDht })
    this.swarm.on('connection', (c) => { c.on('error', () => {}); this.store.replicate(c) })
    // Solo servidor: la unidad se ofrece a quien tenga la llave; no se buscan otros pares.
    this.swarm.join(this.drive.discoveryKey, { server: true, client: false })
    await this.swarm.flush()
  }

  /** Llave pública (hex) de la unidad: con ella cualquiera puede leerla, nadie puede escribirla. */
  get llave () { return b4a.toString(this.drive.key, 'hex') }

  async _descargar (capa) {
    const r = await this.fetch(this.urlApi + capa.ruta, { headers: { accept: 'application/geo+json, application/json' }, signal: AbortSignal.timeout(TIEMPO_MS) })
    if (r.status !== 200) throw new Error(`la API respondió ${r.status}`)
    const buf = b4a.from(await r.arrayBuffer())
    if (buf.byteLength > MAX_BYTES) throw new Error('la respuesta supera el tamaño máximo permitido')
    let datos
    try { datos = JSON.parse(b4a.toString(buf)) } catch { throw new Error('la respuesta no es JSON') }
    if (!datos || datos.type !== 'FeatureCollection' || !Array.isArray(datos.features)) throw new Error('la respuesta no es una colección GeoJSON')
    const malas = propiedadesProhibidas(datos)
    if (malas.length) throw new Error(`contiene propiedades no públicas (${malas.join(', ')}); no se publica`)
    return { buf, meta: datos.metadata || {} }
  }

  /**
   * Consulta la API y escribe en la unidad solo lo que cambió.
   * @returns {Promise<{cambiados: string[], errores: string[]}>}
   */
  async refrescar () {
    const cambiados = []
    const errores = []
    const previoBuf = await this.drive.get('/metadata.json')
    let previo = {}
    try { previo = previoBuf ? JSON.parse(b4a.toString(previoBuf)) : {} } catch {}
    const capas = { ...(previo.capas || {}) }
    for (const capa of CAPAS) {
      try {
        const { buf, meta } = await this._descargar(capa)
        const actual = await this.drive.get(capa.archivo)
        if (!actual || !b4a.equals(actual, buf)) { await this.drive.put(capa.archivo, buf); cambiados.push(capa.archivo) }
        capas[capa.nombre] = {
          archivo: capa.archivo.slice(1), fuente: meta.fuente ?? null, fecha: meta.fecha ?? null,
          licencia: meta.licencia ?? null, nivel_agregacion: meta.nivel_agregacion ?? null
        }
      } catch (e) {
        errores.push(capa.nombre)
        this.log.aviso(`Unidad: no se actualizó «${capa.nombre}»: ${e.message}.`)
      }
    }
    const lista = Object.values(capas)
    if (lista.length) {
      const fechas = lista.map((c) => c.fecha).filter(Boolean).sort()
      const meta = {
        fuente: lista.find((c) => c.fuente)?.fuente ?? null,
        fecha: fechas.length ? fechas[fechas.length - 1] : null,
        licencia: lista.find((c) => c.licencia)?.licencia ?? null,
        capas
      }
      const nuevo = b4a.from(JSON.stringify(meta, null, 2))
      if (!previoBuf || !b4a.equals(previoBuf, nuevo)) { await this.drive.put('/metadata.json', nuevo); cambiados.push('/metadata.json') }
    }
    this.ultimaRevision = new Date().toISOString()
    if (cambiados.length) this.log.info(`Unidad: actualizados ${cambiados.join(', ')}.`)
    return { cambiados, errores }
  }

  /** Primera publicación inmediata y luego cada `refrescoMs`. */
  iniciar () {
    const vuelta = async () => {
      try { await this.refrescar() } catch (e) { this.log.error('Unidad: ' + e.message) }
      if (!this._cerrado) { this._timer = setTimeout(vuelta, this.refrescoMs); this._timer.unref?.() }
    }
    return vuelta()
  }

  async cerrar () {
    this._cerrado = true
    clearTimeout(this._timer)
    await this.swarm?.destroy()
    await this.drive?.close()
    await this.store?.close()
  }
}

module.exports = { Publicador, CAPAS, propiedadesProhibidas }
