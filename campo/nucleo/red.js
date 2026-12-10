'use strict'
// Conexión Hyperswarm del registro: anuncia el discoveryKey del Autobase y replica en cada conexión.
const Hyperswarm = require('hyperswarm')

/**
 * @param {import('./registro').Registro} registro
 * @param {object} [o]
 * @param {Array<string|object>} [o.bootstrap] nodos DHT (en pruebas: `testnet.bootstrap`); por defecto la red pública
 * @param {(clavePublica: Buffer, detalles: object) => boolean|Promise<boolean>} [o.firewall]
 *   Gancho de Hyperswarm: devolver true RECHAZA la conexión. Por ahora no se usa (cualquiera que
 *   conozca el discoveryKey puede conectar; sin la llave de grupo no descifra nada). Pendiente: lista de pares.
 * @param {Hyperswarm} [o.swarm] enjambre existente (si se comparte con el emparejamiento)
 */
async function conectarRed (registro, o = {}) {
  const propio = !o.swarm
  const swarm = o.swarm || new Hyperswarm({
    bootstrap: o.bootstrap,
    firewall: o.firewall || (() => false)
  })
  const alConectar = (conexion) => {
    conexion.on('error', () => {}) // una conexión caída no debe tumbar el proceso
    registro.replicar(conexion)
  }
  swarm.on('connection', alConectar)
  const descubrimiento = swarm.join(registro.base.discoveryKey, { server: true, client: true })
  await descubrimiento.flushed()
  return {
    swarm,
    /** Espera a que se haya buscado a los pares conocidos. */
    async sincronizar () { await swarm.flush() },
    async cerrar () {
      swarm.off('connection', alConectar)
      if (propio) await swarm.destroy()
      else await swarm.leave(registro.base.discoveryKey)
    }
  }
}

module.exports = { conectarRed }
