'use strict'
// Ingesta de visitas del registro P2P hacia la API (POST /api/campo/visitas).
const fs = require('fs')
const path = require('path')
const { huellaFoto } = require('nucleo-campo')

const MAX_LOTE = 200
const TIEMPO_PETICION_MS = 30000

/** Error que no se arregla reintentando (token inválido, URL equivocada...): la ingesta se detiene. */
class ErrorConfiguracion extends Error {}

/** Convierte una visita del registro al esquema de la API. Nunca envía los bytes de la foto. */
function mapearVisita (v) {
  const o = {
    id_visita: v.id_visita,
    version: v.version,
    id_inmueble: v.id_inmueble,
    tecnico: v.tecnico,
    fecha_hora: v.fecha_hora,
    latitud: v.latitud,
    longitud: v.longitud,
    material_predominante: v.material_predominante,
    estado_estructural: v.estado_estructural,
    tipo_ocupacion: v.tipo_ocupacion,
    estado_seguimiento: v.estado_seguimiento
  }
  if (v.observaciones !== undefined && v.observaciones !== null) o.observaciones = v.observaciones
  if (v.foto) { o.tiene_foto = true; o.foto_sha256 = huellaFoto(v.foto) } else o.tiene_foto = false
  return o
}

const clave = (id, version) => `${String(id).toLowerCase()}/${version}`

class Ingesta {
  /**
   * @param {object} o
   * @param {import('nucleo-campo').Registro} o.registro
   * @param {string} o.urlApi base de la API (sin barra final)
   * @param {string} o.token valor de X-Campo-Token
   * @param {string} o.archivo ruta del cursor persistente (JSON)
   */
  constructor (o) {
    this.registro = o.registro
    this.url = `${o.urlApi}/api/campo/visitas`
    this._token = o.token
    this.archivo = o.archivo
    this.log = o.log
    this.fetch = o.fetch || globalThis.fetch
    this.tamLote = Math.min(o.tamLote ?? MAX_LOTE, MAX_LOTE)
    this.intervaloMs = o.intervaloMs ?? 5000
    this.baseMs = o.backoffBaseMs ?? 1000
    this.topeMs = o.backoffTopeMs ?? 5 * 60 * 1000
    this.aleatorio = o.aleatorio || Math.random
    this.detenida = false
    this.motivoDetencion = null
    this.ultimoError = null
    this._parar = false
    this._despertar = null
    this._bucle = null
    this._ultimo = { enVista: 0, pendientes: 0 }
    this._cargar()
  }

  _cargar () {
    let c = null
    try { c = JSON.parse(fs.readFileSync(this.archivo, 'utf-8')) } catch {}
    this.hechas = new Set(c && Array.isArray(c.hechas) ? c.hechas : [])
    this.rechazadas = new Map(c && c.rechazadas ? Object.entries(c.rechazadas) : [])
  }

  _guardar () {
    fs.mkdirSync(path.dirname(this.archivo), { recursive: true })
    const tmp = this.archivo + '.tmp'
    const c = { hechas: [...this.hechas], rechazadas: Object.fromEntries(this.rechazadas) }
    fs.writeFileSync(tmp, JSON.stringify(c), { mode: 0o600 })
    fs.renameSync(tmp, this.archivo)
  }

  /** Conteos de la última lectura de la vista. */
  estadisticas () {
    return {
      enVista: this._ultimo.enVista,
      ingeridas: this.hechas.size,
      pendientes: this._ultimo.pendientes,
      rechazadas: this.rechazadas.size
    }
  }

  /** Lee la vista y devuelve las versiones sin ingerir ni rechazar, en orden (id_visita, version). */
  async leerPendientes () {
    await this.registro.actualizar().catch(() => {})
    const snap = await this.registro.vista.snapshot()
    const pend = []
    let total = 0
    try {
      for await (const e of snap.createReadStream({ gte: 'visitas/', lt: 'visitas0' })) {
        total++
        const v = e.value
        const k = clave(v.id_visita, v.version)
        if (!this.hechas.has(k) && !this.rechazadas.has(k)) pend.push(v)
      }
    } finally { await snap.close?.() }
    this._ultimo = { enVista: total, pendientes: pend.length }
    return pend
  }

  /** Un ciclo: envía todo lo pendiente por lotes. Lanza ErrorConfiguracion si hay que detenerse. */
  async ciclo () {
    const pend = await this.leerPendientes()
    for (let i = 0; i < pend.length && !this._parar; i += this.tamLote) {
      await this._enviarLote(pend.slice(i, i + this.tamLote))
      this._ultimo.pendientes = Math.max(0, this._ultimo.pendientes - Math.min(this.tamLote, pend.length - i))
    }
    return this.estadisticas()
  }

  async _enviarLote (lote) {
    const cuerpo = JSON.stringify({ visitas: lote.map(mapearVisita) })
    let intento = 0
    while (!this._parar) {
      let resp = null
      let motivo
      try {
        resp = await this.fetch(this.url, {
          method: 'POST',
          headers: { 'content-type': 'application/json', 'x-campo-token': this._token },
          body: cuerpo,
          signal: AbortSignal.timeout(TIEMPO_PETICION_MS)
        })
      } catch (e) {
        motivo = 'sin conexión con la API' + (e && e.cause && e.cause.code ? ` (${e.cause.code})` : '')
      }
      if (resp) {
        if (resp.status === 200) {
          let datos = null
          try { datos = await resp.json() } catch {}
          if (datos && Array.isArray(datos.resultados)) { this._registrar(lote, datos.resultados); this.ultimoError = null; return }
          motivo = 'respuesta de la API ilegible'
        } else if (resp.status === 401) {
          throw new ErrorConfiguracion('La API rechazó el token (401). Revise CAMPO_INGEST_TOKEN; la ingesta queda detenida.')
        } else if (resp.status >= 500 || resp.status === 429 || resp.status === 408) {
          motivo = `la API respondió ${resp.status}`
        } else {
          throw new ErrorConfiguracion(`La API respondió ${resp.status} al recibir visitas. Revise CAMPO_URL_API; la ingesta queda detenida.`)
        }
        resp.body?.cancel?.().catch(() => {})
      }
      this.ultimoError = motivo
      const espera = this._espera(intento++)
      this.log.aviso(`Ingesta: ${motivo}; se reintenta en ${Math.round(espera / 1000)} s (intento ${intento}).`)
      await this._dormir(espera)
    }
  }

  /** Retroceso exponencial con jitter (entre 50 % y 100 % del valor), con tope. */
  _espera (intento) {
    const bruto = Math.min(this.topeMs, this.baseMs * 2 ** Math.min(intento, 20))
    return Math.round(bruto * (0.5 + this.aleatorio() * 0.5))
  }

  _registrar (lote, resultados) {
    const porClave = new Map()
    for (const r of resultados) if (r && r.id_visita != null) porClave.set(clave(r.id_visita, r.version), r)
    let ok = 0; let rech = 0
    for (const v of lote) {
      const k = clave(v.id_visita, v.version)
      const r = porClave.get(k)
      if (!r) continue // sin veredicto: sigue pendiente
      if (r.estado === 'aceptada' || r.estado === 'duplicada') { this.hechas.add(k); ok++ } else if (r.estado === 'rechazada') {
        this.rechazadas.set(k, String(r.motivo || 'sin motivo').slice(0, 300))
        rech++
        this.log.aviso(`Ingesta: la API rechazó la visita ${v.id_visita} versión ${v.version} (motivo en el cursor local).`)
      }
    }
    this._guardar()
    this.log.info(`Ingesta: lote de ${lote.length} (confirmadas ${ok}, rechazadas ${rech}).`)
  }

  _dormir (ms, ocioso = false) {
    return new Promise((resolve) => {
      const t = setTimeout(fin, ms)
      const self = this
      function fin () { clearTimeout(t); self._despertar = null; self._ocioso = false; resolve() }
      this._despertar = fin
      this._ocioso = ocioso
    })
  }

  /** Despierta el bucle si está en reposo (por ejemplo, al llegar datos nuevos); no acorta los reintentos. */
  despertar () { if (this._despertar && this._ocioso) this._despertar() }

  /** Inicia el bucle de ingesta en segundo plano. */
  iniciar () {
    if (this._bucle) return this._bucle
    this._bucle = (async () => {
      while (!this._parar) {
        try { await this.ciclo() } catch (e) {
          if (e instanceof ErrorConfiguracion) {
            this.detenida = true
            this.motivoDetencion = e.message
            this.log.error('Ingesta detenida: ' + e.message)
            return
          }
          this.ultimoError = e.message
          this.log.error('Ingesta: ' + e.message)
        }
        await this._dormir(this.intervaloMs, true)
      }
    })()
    return this._bucle
  }

  async detener () {
    this._parar = true
    if (this._despertar) this._despertar()
    if (this._bucle) await this._bucle
  }
}

module.exports = { Ingesta, ErrorConfiguracion, mapearVisita, MAX_LOTE }
