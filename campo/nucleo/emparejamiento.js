'use strict'
// Emparejamiento ciego (blind-pairing): el indexador invita, el técnico se une y recibe las llaves del grupo.
const BlindPairing = require('blind-pairing')
const Hyperswarm = require('hyperswarm')
const z32 = require('z32')
const b4a = require('b4a')

const VIGENCIA_MS = 24 * 60 * 60 * 1000

/**
 * Crea una invitación de un solo uso con vigencia (24 h por defecto) y escucha a quien se una.
 * Al llegar un candidato válido: agrega su clave de escritor (op `agregar-escritor`) y le confirma
 * { key: bootstrap, encryptionKey }. El `userData` del candidato es su clave de escritor (32 bytes).
 * @param {import('./registro').Registro} registro registro del indexador (o del bootstrap)
 * @param {object} o  { swarm: Hyperswarm ya creado | bootstrap: nodos DHT, vigenciaMs, ahora }
 * @returns {Promise<{invitacion: string, expira: number, cerrar: Function, usada: Function}>}
 */
async function crearInvitacion (registro, o = {}) {
  const swarm = o.swarm || new Hyperswarm({ bootstrap: o.bootstrap })
  const swarmPropio = !o.swarm
  const expira = (o.ahora ? o.ahora() : Date.now()) + (o.vigenciaMs ?? VIGENCIA_MS)
  const { invite, publicKey, discoveryKey } = BlindPairing.createInvite(registro.base.key, { expires: expira })
  const blind = new BlindPairing(swarm)
  let usada = false

  const miembro = blind.addMember({
    discoveryKey,
    async onadd (candidato) {
      try {
        const ahora = o.ahora ? o.ahora() : Date.now()
        if (usada || ahora > expira) return candidato.deny()
        candidato.open(publicKey)
        const clave = candidato.userData
        if (!b4a.isBuffer(clave) || clave.byteLength !== 32) return candidato.deny()
        usada = true // un solo uso: se marca antes de cualquier espera
        await registro.agregarEscritor(b4a.toString(clave, 'hex'), false)
        candidato.confirm({ key: registro.base.key, encryptionKey: registro.base.encryptionKey })
      } catch {
        candidato.deny()
      }
    }
  })
  await miembro.flushed()

  return {
    invitacion: z32.encode(invite),
    expira,
    usada: () => usada,
    async cerrar () {
      await blind.close()
      if (swarmPropio) await swarm.destroy()
    }
  }
}

/**
 * Usa una invitación. `claveEscritor` es la clave (hex) del escritor local, ver `claveEscritorPrevia`.
 * @returns {Promise<{bootstrap: string, encryptionKey: Buffer}>}
 */
async function unirse (invitacion, { claveEscritor, swarm: swarmDado, bootstrap, tiempoMs = 30000 }) {
  let invite
  try { invite = z32.decode(String(invitacion).trim()) } catch { throw new Error('La invitación no es válida.') }
  const swarm = swarmDado || new Hyperswarm({ bootstrap })
  const blind = new BlindPairing(swarm)
  const userData = b4a.from(claveEscritor, 'hex')
  let temporizador
  try {
    const candidato = blind.addCandidate({ invite, userData, onadd () {} })
    const tope = new Promise((_, rechazar) => {
      temporizador = setTimeout(() => rechazar(new Error('No se pudo completar el emparejamiento: invitación vencida, usada o sin conexión con el indexador.')), tiempoMs)
    })
    await Promise.race([candidato.pairing, tope])
    const r = candidato.paired
    if (!r || !r.key || !r.encryptionKey) throw new Error('El emparejamiento fue rechazado.')
    return { bootstrap: b4a.toString(r.key, 'hex'), encryptionKey: b4a.from(r.encryptionKey) }
  } finally {
    clearTimeout(temporizador)
    await blind.close()
    if (!swarmDado) await swarm.destroy()
  }
}

module.exports = { crearInvitacion, unirse, VIGENCIA_MS }
