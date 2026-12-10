'use strict'
// Lógica de la app de campo sobre `nucleo`: bóveda, emparejamiento, lista y visitas.
// No depende de Electron: corre en el worker de Bare (y en Node, para las pruebas).
const fs = require('fs')
const path = require('path')
const nucleo = require('nucleo-campo')
const { guardarLista, leerLista } = require('./lista')
const { construirVisita, validarFormulario } = require('./formulario')

const MIN_FRASE = 12
const AJUSTES = 'ajustes.json'

class ErrorApp extends Error {}

class Servicio {
  /**
   * @param {object} o
   * @param {string} o.dir carpeta de datos de la app
   * @param {string} [o.version]
   * @param {Array} [o.bootstrapDht] nodos DHT (solo pruebas)
   * @param {object} [o.opcionesBoveda] parámetros Argon2id reducidos (solo pruebas)
   */
  constructor ({ dir, version = '0.0.0', bootstrapDht, opcionesBoveda }) {
    this.dir = dir
    this.version = version
    this.bootstrapDht = bootstrapDht
    this.opcionesBoveda = opcionesBoveda || {}
    this.dirBoveda = path.join(dir, 'boveda')
    this.dirAlmacen = path.join(dir, 'almacen')
    this.frase = null // solo en memoria mientras la bóveda está abierta; nunca se guarda ni se registra
    this.llaves = null
    this.registro = null
    this.red = null
  }

  get hayBoveda () { return fs.existsSync(path.join(this.dirBoveda, 'boveda.json')) }
  get abierto () { return this.llaves !== null }
  get emparejado () { return this.registro !== null }

  ajustes () {
    try { return JSON.parse(fs.readFileSync(path.join(this.dir, AJUSTES), 'utf-8')) } catch { return {} }
  }

  guardarAjustes (a) {
    const actuales = this.ajustes()
    const nuevos = {
      ...actuales,
      ...(typeof a.urlApi === 'string' ? { urlApi: a.urlApi.trim() } : {}),
      ...(typeof a.tecnico === 'string' ? { tecnico: a.tecnico.trim().slice(0, 60) } : {})
    }
    fs.mkdirSync(this.dir, { recursive: true })
    fs.writeFileSync(path.join(this.dir, AJUSTES), JSON.stringify(nuevos), { mode: 0o600 })
    return nuevos
  }

  estado () {
    return {
      version: this.version,
      hayBoveda: this.hayBoveda,
      abierto: this.abierto,
      emparejado: this.emparejado,
      grupo: this.registro ? this.registro.clave.slice(0, 8) : null,
      pares: this.red ? this.red.swarm.connections.size : 0,
      ajustes: this.ajustes()
    }
  }

  async crearBoveda (frase, confirmacion) {
    if (this.hayBoveda) throw new ErrorApp('Ya existe una bóveda en este equipo. Desbloquéala con tu frase.')
    if (typeof frase !== 'string' || frase.length < MIN_FRASE) throw new ErrorApp(`La frase de paso debe tener al menos ${MIN_FRASE} caracteres.`)
    if (frase !== confirmacion) throw new ErrorApp('Las dos frases no coinciden.')
    this.llaves = nucleo.crearBoveda(this.dirBoveda, frase, this.opcionesBoveda)
    this.frase = frase
    return this.estado()
  }

  async abrirBoveda (frase) {
    if (!this.hayBoveda) throw new ErrorApp('Aún no hay una bóveda en este equipo.')
    let llaves
    try {
      llaves = nucleo.abrirBoveda(this.dirBoveda, String(frase))
    } catch (e) {
      if (/incorrecta|alterada/.test(e.message)) throw new ErrorApp('Frase de paso incorrecta.')
      throw new ErrorApp(e.message)
    }
    this.llaves = llaves
    this.frase = String(frase)
    if (llaves.bootstrap) await this._abrirRegistro()
    return this.estado()
  }

  async _abrirRegistro () {
    const lista = this.leerLista()
    this.registro = await nucleo.crearRegistro({
      almacen: this.dirAlmacen,
      bootstrap: this.llaves.bootstrap,
      encryptionKey: this.llaves.encryptionKey,
      primaryKey: this.llaves.primaryKey,
      llaveEnvoltura: this.llaves.llaveEnvoltura,
      listas: lista ? lista.listas : null
    })
    this.red = await nucleo.conectarRed(this.registro, { bootstrap: this.bootstrapDht })
  }

  async emparejar (invitacion) {
    if (!this.abierto) throw new ErrorApp('Desbloquea la bóveda primero.')
    if (this.emparejado) throw new ErrorApp('Este equipo ya está emparejado.')
    if (!String(invitacion || '').trim()) throw new ErrorApp('Pega la invitación.')
    const claveEscritor = await nucleo.claveEscritorPrevia(this.dirAlmacen, this.llaves.primaryKey)
    let r
    try {
      r = await nucleo.unirse(invitacion, { claveEscritor, bootstrap: this.bootstrapDht })
    } catch (e) { throw new ErrorApp(e.message) }
    nucleo.guardarBootstrap(this.dirBoveda, this.frase, r.bootstrap, r.encryptionKey)
    this.llaves = nucleo.abrirBoveda(this.dirBoveda, this.frase)
    await this._abrirRegistro()
    await this.registro.esperarEscritura(15000)
    return this.estado()
  }

  // ---- lista de visitas (guardada cifrada) ----

  leerLista () {
    if (!this.llaves) return null
    try { return leerLista(this.dir, this.llaves.llaveEnvoltura) } catch { return null }
  }

  /** Guarda la lista descargada de la API y actualiza las listas cerradas del registro. */
  guardarListaDescargada (descarga) {
    if (!this.abierto) throw new ErrorApp('Desbloquea la bóveda primero.')
    const lista = { ...descarga, descargada: new Date().toISOString() }
    guardarLista(this.dir, this.llaves.llaveEnvoltura, lista)
    if (this.registro) this.registro.listas = lista.listas
    if (lista.tecnico && !this.ajustes().tecnico) this.guardarAjustes({ tecnico: lista.tecnico })
    return lista
  }

  // ---- visitas ----

  _exigirRegistro () {
    if (!this.registro) throw new ErrorApp('Este equipo aún no está emparejado.')
    return this.registro
  }

  async visitas () {
    const r = this._exigirRegistro()
    const actuales = await r.listarActuales()
    const pendientes = await r.pendientesDeSincronizar()
    // `pendientesDeSincronizar()` solo da un número. Heurística para marcar visitas: las versiones más recientes
    // escritas por este técnico son las que el indexador aún no confirma.
    const marcadas = new Set()
    const tecnico = this.ajustes().tecnico
    if (pendientes > 0 && tecnico) {
      const propias = []
      for (const v of actuales) {
        for (const x of await r.versiones(v.id_visita)) if (x.tecnico === tecnico) propias.push(x)
      }
      propias.sort((a, b) => (a.fecha_hora < b.fecha_hora ? 1 : -1))
      for (const x of propias.slice(0, pendientes)) marcadas.add(x.id_visita)
    }
    // La foto (hasta 300 KB) no viaja en el listado; se pide con `visita(id)`.
    const visitas = actuales.map(({ foto, ...resto }) => ({ ...resto, tieneFoto: Boolean(foto), pendiente: marcadas.has(resto.id_visita) }))
    return { visitas, pendientes }
  }

  async visita (id) { return this._exigirRegistro().visita(id) }

  async versiones (id) { return this._exigirRegistro().versiones(id) }

  /**
   * Crea una visita o, con `id_visita`, una versión nueva de la existente.
   * @returns {{ok: boolean, errores?: string[], porCampo?: object, visita?: object}}
   */
  async guardarVisita (valores) {
    const r = this._exigirRegistro()
    const tecnico = this.ajustes().tecnico
    if (!tecnico) return { ok: false, errores: ['Escribe el nombre del técnico en Ajustes.'], porCampo: { _general: ['Escribe el nombre del técnico en Ajustes.'] } }
    const lista = this.leerLista()
    const listas = lista ? lista.listas : null
    let previa = null
    if (valores.id_visita) {
      previa = await r.visita(valores.id_visita)
      if (!previa) throw new ErrorApp('No existe la visita que se quiere editar.')
    }
    const visita = construirVisita(valores, { id_inmueble: valores.id_inmueble, tecnico, previa })
    const v = validarFormulario(visita, listas)
    if (!v.ok) return { ok: false, errores: v.errores, porCampo: v.porCampo }
    if (previa) await r.editarVisita(visita) // versión nueva: la anterior se conserva
    else await r.agregarVisita(visita)
    return { ok: true, visita }
  }

  async cerrar () {
    if (this.red) await this.red.cerrar().catch(() => {})
    if (this.registro) await this.registro.cerrar().catch(() => {})
    this.red = null
    this.registro = null
    this.llaves = null
    this.frase = null
  }
}

module.exports = { Servicio, ErrorApp, MIN_FRASE }
