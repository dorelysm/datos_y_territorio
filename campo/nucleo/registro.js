'use strict'
// Registro de visitas: Autobase multiescritor + vista Hyperbee (DR-004, FR-044, NFR-013).
const Corestore = require('corestore')
const Autobase = require('autobase')
const Hyperbee = require('hyperbee')
const b4a = require('b4a')
const sodium = require('sodium-universal')
const { validarVisita } = require('./esquema')

const ANCHO_VERSION = 6
const relleno = (n) => String(n).padStart(ANCHO_VERSION, '0')
const hex = (k) => b4a.toString(k, 'hex')
const RE_CLAVE = /^[0-9a-f]{64}$/

/**
 * Vista Hyperbee (la crea Autobase; solo depende de `store`).
 *   visitas/<id>/<version>   cada versión, solo se agrega
 *   actual/<id>              número de la última versión
 *   origen/<id>/<version>    clave (hex) del escritor que la agregó
 *   indexadores/<clave>      escritores con permiso para agregar escritores
 */
function abrirVista (store) {
  return new Hyperbee(store.get('vista'), { keyEncoding: 'utf-8', valueEncoding: 'json', extension: false })
}

/**
 * `apply` determinista. Las operaciones inválidas o no autorizadas se ignoran (nunca lanzan),
 * así todos los pares llegan a la misma vista aunque reciban datos de escritores maliciosos.
 */
function crearApply (obtenerBase) {
  return async function apply (nodes, view, host) {
    const lote = view.batch({ update: false })
    try {
      for (const nodo of nodes) {
        const op = nodo.value
        if (!op || typeof op !== 'object') continue
        const desde = hex(nodo.from.key)
        if (op.tipo === 'visita') await aplicarVisita(lote, op.visita, desde)
        else if (op.tipo === 'agregar-escritor') await aplicarEscritor(lote, host, op, desde, obtenerBase())
      }
      await lote.flush()
    } catch (e) {
      await lote.close()
      throw e
    }
  }
}

async function aplicarVisita (lote, v, desde) {
  // Solo validación estructural: las listas cerradas se revisan al capturar, no aquí (determinismo).
  if (!validarVisita(v, null).ok) return
  const sufijo = `${v.id_visita}/${relleno(v.version)}`
  if (v.version > 10 ** ANCHO_VERSION - 1) return
  if (await lote.get(`visitas/${sufijo}`)) return // nunca se sobrescribe; un duplicado idéntico se ignora
  await lote.put(`visitas/${sufijo}`, v)
  await lote.put(`origen/${sufijo}`, desde)
  const actual = await lote.get(`actual/${v.id_visita}`)
  if (!actual || actual.value < v.version) await lote.put(`actual/${v.id_visita}`, v.version)
}

async function aplicarEscritor (lote, host, op, desde, base) {
  if (typeof op.clave !== 'string' || !RE_CLAVE.test(op.clave)) return
  const esBootstrap = desde === hex(base.key)
  if (!esBootstrap && !(await lote.get(`indexadores/${desde}`))) return // solo indexadores autorizan
  const indexador = op.indexador === true
  if (indexador) await lote.put(`indexadores/${op.clave}`, true)
  await host.addWriter(b4a.from(op.clave, 'hex'), { indexer: indexador })
}

function abrirStore (almacen, primaryKey) {
  if (typeof almacen !== 'string') return almacen // ya es un Corestore
  return new Corestore(almacen, primaryKey ? { primaryKey, unsafe: true } : {})
}

/** Envuelve/desenvuelve la llave de grupo en disco con XChaCha20-Poly1305 (formato propio, versión 1). */
function envoltura (llave) {
  const N = sodium.crypto_aead_xchacha20poly1305_ietf_NPUBBYTES
  const A = sodium.crypto_aead_xchacha20poly1305_ietf_ABYTES
  return {
    encrypt: async (valor) => {
      const salida = b4a.alloc(N + valor.byteLength + A)
      const nonce = salida.subarray(0, N)
      sodium.randombytes_buf(nonce)
      sodium.crypto_aead_xchacha20poly1305_ietf_encrypt(salida.subarray(N), valor, null, null, nonce, llave)
      return { value: salida, type: 1 }
    },
    decrypt: async ({ value }) => {
      const nonce = value.subarray(0, N)
      const cifrado = value.subarray(N)
      const salida = b4a.alloc(cifrado.byteLength - A)
      try {
        sodium.crypto_aead_xchacha20poly1305_ietf_decrypt(salida, null, cifrado, null, nonce, llave)
      } catch {
        throw new Error('No se pudo descifrar el almacén local: la llave no corresponde.')
      }
      return { value: salida, rotated: false }
    }
  }
}

/** Clave pública (hex) que tendrá el escritor local de este almacén, antes de conocer el grupo. */
async function claveEscritorPrevia (almacen, primaryKey) {
  const store = abrirStore(almacen, primaryKey)
  try {
    return hex(await Autobase.getLocalKey(store))
  } finally { await store.close() }
}

class Registro {
  constructor ({ almacen, bootstrap, encryptionKey, primaryKey, llaveEnvoltura, listas, ackInterval }) {
    if (!encryptionKey) throw new Error('Falta la llave de cifrado del grupo (encryptionKey).')
    this.listas = listas || null
    this.almacen = typeof almacen === 'string' ? almacen : null
    this.store = abrirStore(almacen, primaryKey)
    const manejadores = {
      valueEncoding: 'json',
      open: abrirVista,
      apply: crearApply(() => this.base),
      encryptionKey,
      encrypt: true,
      ackInterval: ackInterval ?? 1000
    }
    // Con llaveEnvoltura, Autobase guarda la llave de grupo en disco envuelta (no en claro).
    if (llaveEnvoltura) manejadores.blindEncryption = envoltura(llaveEnvoltura)
    this.base = new Autobase(this.store, bootstrap ? b4a.from(bootstrap, 'hex') : null, manejadores)
  }

  async _listo () {
    await this.base.ready()
    this.clave = hex(this.base.key) // llave de arranque (bootstrap) del grupo
    this.claveEscritor = hex(this.base.local.key)
  }

  /** Clave pública (hex) del escritor local; se entrega al emparejar. */
  get escritorLocal () { return this.claveEscritor }

  get vista () { return this.base.view }

  /** Agrega una visita nueva (version 1 o la indicada). Valida antes; lanza Error con los mensajes en español. */
  async agregarVisita (v) {
    const r = validarVisita(v, this.listas)
    if (!r.ok) {
      const e = new Error('Visita inválida: ' + r.errores.join(' '))
      e.errores = r.errores
      throw e
    }
    await this.base.append({ tipo: 'visita', visita: v })
    return v
  }

  /** Crea la versión siguiente de una visita existente; la anterior se conserva. */
  async editarVisita (cambios) {
    const id = cambios && cambios.id_visita
    const ultima = await this.versiones(id)
    if (ultima.length === 0) throw new Error(`No existe la visita ${id}.`)
    const nueva = { ...cambios, version: ultima[ultima.length - 1].version + 1 }
    return this.agregarVisita(nueva)
  }

  /** Última versión de una visita (o null). */
  async visita (id) {
    const v = await this.vista.snapshot()
    try {
      const act = await v.get(`actual/${id}`)
      if (!act) return null
      const e = await v.get(`visitas/${id}/${relleno(act.value)}`)
      return e ? e.value : null
    } finally { await v.close?.() }
  }

  /** Todas las versiones de una visita, de la más antigua a la más reciente. */
  async versiones (id) {
    const v = await this.vista.snapshot()
    const salida = []
    try {
      for await (const e of v.createReadStream({ gte: `visitas/${id}/`, lt: `visitas/${id}0` })) salida.push(e.value)
    } finally { await v.close?.() }
    return salida
  }

  /** Última versión de cada visita, ordenadas por id_visita. */
  async listarActuales () {
    const v = await this.vista.snapshot()
    const salida = []
    try {
      for await (const e of v.createReadStream({ gte: 'actual/', lt: 'actual0' })) {
        const id = e.key.slice('actual/'.length)
        const x = await v.get(`visitas/${id}/${relleno(e.value)}`)
        if (x) salida.push(x.value)
      }
    } finally { await v.close?.() }
    return salida
  }

  /**
   * Número de versiones de visita escritas por este equipo que el indexador aún no confirma.
   * Heurística: se cuentan las entradas `origen/*` de este escritor presentes en la vista actual
   * pero ausentes en la vista firmada (`view.core.signedLength`, avanza cuando el quórum de
   * indexadores reconoce el estado). Sin conexión nada se firma, así que todo queda pendiente.
   */
  async pendientesDeSincronizar () {
    const firmadas = this.vista.core.signedLength
    const actual = await this.vista.snapshot()
    const firmada = firmadas > 0 ? this.vista.checkout(firmadas) : null
    let n = 0
    try {
      for await (const e of actual.createReadStream({ gte: 'origen/', lt: 'origen0' })) {
        if (e.value !== this.claveEscritor) continue
        const sufijo = e.key.slice('origen/'.length)
        if (!firmada || !(await firmada.get(`visitas/${sufijo}`))) n++
      }
    } finally {
      await actual.close?.()
      await firmada?.close?.()
    }
    return n
  }

  /** Agrega un escritor (solo surte efecto si este par es el bootstrap o un indexador). */
  async agregarEscritor (clave, indexador = false) {
    await this.base.append({ tipo: 'agregar-escritor', clave, indexador })
  }

  /** Espera hasta que este par sea escritor (tras emparejar y sincronizar). */
  async esperarEscritura (ms = 30000) {
    if (this.base.writable) return true
    return new Promise((resolve) => {
      const t = setTimeout(() => { this.base.off('writable', ok); resolve(false) }, ms)
      const ok = () => { clearTimeout(t); resolve(true) }
      this.base.once('writable', ok)
    })
  }

  async actualizar () { await this.base.update() }

  /** Replica con un stream (o `true`/`false` como iniciador). Devuelve el stream. */
  replicar (stream) { return this.store.replicate(stream) }

  async cerrar () {
    await this.base.close()
    await this.store.close()
  }
}

/**
 * Abre (o crea) el registro.
 * @param {object} o
 * @param {string} o.almacen carpeta del Corestore
 * @param {string|Buffer} [o.bootstrap] llave de arranque (hex); sin ella se crea un grupo nuevo
 * @param {Buffer} o.encryptionKey llave de grupo (32 bytes)
 * @param {Buffer} [o.primaryKey] llave primaria del Corestore (la custodia la bóveda)
 * @param {object} [o.listas] listas cerradas para validar al capturar
 */
async function crearRegistro (o) {
  const r = new Registro(o)
  await r._listo()
  return r
}

module.exports = { crearRegistro, claveEscritorPrevia, Registro }
