'use strict'
// Invitaciones por técnico. Se guarda solo lo necesario para VERIFICAR la invitación (clave pública y
// discoveryKey), no la semilla: la cadena de invitación se imprime una vez y no queda en disco.
const fs = require('fs')
const path = require('path')
const BlindPairing = require('blind-pairing')
const Hyperswarm = require('hyperswarm')
const z32 = require('z32')
const b4a = require('b4a')

const ARCHIVO = 'invitaciones.json'
const VIGENCIA_H = 24
const GRACIA_CIERRE_MS = 2 * 60 * 1000
const RE_USUARIO = /^[\w.@-]{1,60}$/

function cargar (dir) {
  try { const j = JSON.parse(fs.readFileSync(path.join(dir, ARCHIVO), 'utf-8')); return Array.isArray(j) ? j : [] } catch { return [] }
}

function guardar (dir, lista) {
  fs.mkdirSync(dir, { recursive: true })
  const destino = path.join(dir, ARCHIVO)
  const tmp = destino + '.tmp'
  fs.writeFileSync(tmp, JSON.stringify(lista, null, 2), { mode: 0o600 })
  fs.renameSync(tmp, destino)
}

const vigente = (e, ahora) => !e.usada && !e.revocada && e.expira > ahora

/**
 * Crea una invitación de un solo uso para un técnico. No requiere red: el nodo `servir` la atiende.
 * @returns {{invitacion: string, expira: number, reemplazadas: number}}
 */
function crearInvitacionTecnico (dir, bootstrapHex, { usuario, horas = VIGENCIA_H, reemplazar = false, ahora = Date.now() }) {
  if (!usuario || !RE_USUARIO.test(usuario)) throw new Error('Indique el técnico con --tecnico <usuario> (letras, números, . _ @ -).')
  if (!Number.isFinite(horas) || horas <= 0 || horas > 24 * 30) throw new Error('--horas debe estar entre 0 y 720.')
  const lista = cargar(dir)
  const activas = lista.filter((e) => e.usuario === usuario && vigente(e, ahora))
  if (activas.length && !reemplazar) {
    throw new Error(`«${usuario}» ya tiene una invitación vigente sin usar. Use --reemplazar para anularla y crear otra.`)
  }
  for (const e of activas) e.revocada = true
  const expira = ahora + horas * 3600 * 1000
  const { invite, publicKey, discoveryKey, id } = BlindPairing.createInvite(b4a.from(bootstrapHex, 'hex'), { expires: expira })
  lista.push({
    id: b4a.toString(id, 'hex'), usuario, publicKey: b4a.toString(publicKey, 'hex'),
    discoveryKey: b4a.toString(discoveryKey, 'hex'), creada: ahora, expira, usada: false, revocada: false
  })
  guardar(dir, lista)
  return { invitacion: z32.encode(invite), expira, reemplazadas: activas.length }
}

/** Atiende las invitaciones guardadas: confirma al técnico, lo agrega como escritor y marca la invitación usada. */
class Emparejador {
  constructor ({ registro, dir, log, bootstrapDht, ahora, revisarMs = 5000 }) {
    this.registro = registro
    this.dir = dir
    this.log = log
    this.ahora = ahora || Date.now
    this.revisarMs = revisarMs
    this.swarm = new Hyperswarm({ bootstrap: bootstrapDht })
    this.blind = new BlindPairing(this.swarm)
    this.miembros = new Map() // id -> miembro
    this._usadas = new Set()
    this._cierres = new Map() // id -> instante en que se dejó de considerar activa
    this._timer = null
  }

  async iniciar () {
    await this.revisar()
    this._timer = setInterval(() => this.revisar().catch((e) => this.log.error('Invitaciones: ' + e.message)), this.revisarMs)
    this._timer.unref?.()
  }

  /** Recarga el archivo: atiende invitaciones nuevas y deja de atender las vencidas, usadas o revocadas. */
  async revisar () {
    const ahora = this.ahora()
    for (const e of cargar(this.dir)) {
      const activa = vigente(e, ahora) && !this._usadas.has(e.id)
      const miembro = this.miembros.get(e.id)
      if (activa && !miembro) await this._atender(e)
      else if (!activa && miembro) {
        // Tras usarse se espera un rato antes de cerrar: cerrar el miembro corta la respuesta que aún se está entregando.
        const desde = this._cierres.get(e.id) ?? this._cierres.set(e.id, ahora).get(e.id)
        if (ahora - desde >= GRACIA_CIERRE_MS) { this.miembros.delete(e.id); this._cierres.delete(e.id); await miembro.close().catch(() => {}) }
      }
    }
  }

  async _atender (e) {
    const publicKey = b4a.from(e.publicKey, 'hex')
    const miembro = this.blind.addMember({
      discoveryKey: b4a.from(e.discoveryKey, 'hex'),
      onadd: async (candidato) => {
        try {
          if (this._usadas.has(e.id) || this.ahora() > e.expira) return candidato.deny()
          candidato.open(publicKey)
          const clave = candidato.userData
          if (!b4a.isBuffer(clave) || clave.byteLength !== 32) return candidato.deny()
          this._usadas.add(e.id) // un solo uso: se marca antes de cualquier espera
          await this.registro.agregarEscritor(b4a.toString(clave, 'hex'), false)
          const lista = cargar(this.dir)
          const f = lista.find((x) => x.id === e.id)
          if (f) { f.usada = true; f.usadaEn = this.ahora(); guardar(this.dir, lista) }
          candidato.confirm({ key: this.registro.base.key, encryptionKey: this.registro.base.encryptionKey })
          this.log.info(`Emparejamiento: se unió el técnico «${e.usuario}».`)
        } catch {
          candidato.deny()
        }
      }
    })
    this.miembros.set(e.id, miembro)
    await miembro.flushed()
  }

  async cerrar () {
    clearInterval(this._timer)
    await this.blind.close()
    await this.swarm.destroy()
  }
}

module.exports = { crearInvitacionTecnico, Emparejador, cargar, vigente, VIGENCIA_H }
