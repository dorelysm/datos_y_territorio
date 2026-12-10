'use strict'
// Nodo central: indexador del registro P2P + emparejamiento + ingesta a la API + unidad Hyperdrive.
const fs = require('fs')
const path = require('path')
const { crearRegistro, conectarRed, crearBoveda, abrirBoveda, guardarBootstrap } = require('nucleo-campo')
const { crearLog } = require('./log')
const { Ingesta } = require('./ingesta')
const { Publicador } = require('./publicador')
const { Emparejador, cargar: cargarInvitaciones } = require('./invitaciones')

const rutas = (dir) => ({
  registro: path.join(dir, 'registro'),
  unidad: path.join(dir, 'unidad'),
  cursor: path.join(dir, 'ingesta.json'),
  estado: path.join(dir, 'estado.json')
})

/** Crea la bóveda y el grupo (registro bootstrap). Devuelve el identificador público del grupo. */
async function iniciarGrupo (dir, frase, { opcionesBoveda } = {}) {
  const k = crearBoveda(dir, frase, opcionesBoveda)
  const registro = await crearRegistro({
    almacen: rutas(dir).registro, encryptionKey: k.encryptionKey, primaryKey: k.primaryKey, llaveEnvoltura: k.llaveEnvoltura
  })
  const clave = registro.clave
  await registro.cerrar()
  guardarBootstrap(dir, frase, clave)
  return clave
}

/** Lee el último estado guardado por `servir`. */
function leerEstado (dir) {
  try { return JSON.parse(fs.readFileSync(rutas(dir).estado, 'utf-8')) } catch { return null }
}

function procesoVivo (pid) {
  if (!pid) return false
  try { process.kill(pid, 0); return true } catch (e) { return e.code === 'EPERM' }
}

/**
 * Abre el nodo (sin iniciar bucles). `cfg`: { dir, urlApi, token, frase, refrescoMin }.
 * `opc`: { bootstrapDht, fetch, log, intervaloIngestaMs, backoffBaseMs, backoffTopeMs, refrescoMs, revisarInvitacionesMs }
 */
async function crearNodo (cfg, opc = {}) {
  const log = opc.log || crearLog(() => [cfg.token, cfg.frase])
  const k = abrirBoveda(cfg.dir, cfg.frase)
  if (!k.bootstrap) throw new Error('El grupo no está iniciado: ejecute primero «iniciar».')
  const r = rutas(cfg.dir)
  const registro = await crearRegistro({
    almacen: r.registro, bootstrap: k.bootstrap, encryptionKey: k.encryptionKey, primaryKey: k.primaryKey, llaveEnvoltura: k.llaveEnvoltura
  })
  const red = await conectarRed(registro, { bootstrap: opc.bootstrapDht })
  const emparejador = new Emparejador({ registro, dir: cfg.dir, log, bootstrapDht: opc.bootstrapDht, revisarMs: opc.revisarInvitacionesMs })
  const ingesta = new Ingesta({
    registro, urlApi: cfg.urlApi, token: cfg.token, archivo: r.cursor, log, fetch: opc.fetch,
    intervaloMs: opc.intervaloIngestaMs, backoffBaseMs: opc.backoffBaseMs, backoffTopeMs: opc.backoffTopeMs
  })
  const publicador = new Publicador({
    dir: r.unidad, urlApi: cfg.urlApi, log, fetch: opc.fetch, bootstrapDht: opc.bootstrapDht,
    refrescoMs: opc.refrescoMs ?? cfg.refrescoMin * 60 * 1000
  })
  await publicador.abrir()

  let temporizador = null
  const guardarEstado = (enEjecucion = true) => {
    const e = ingesta.estadisticas()
    const datos = {
      enEjecucion, pid: enEjecucion ? process.pid : null, actualizado: new Date().toISOString(),
      grupo: registro.clave, visitasEnVista: e.enVista, ingeridas: e.ingeridas, pendientes: e.pendientes,
      rechazadas: e.rechazadas, ingestaDetenida: ingesta.detenida, ingestaMotivo: ingesta.motivoDetencion,
      llaveUnidad: publicador.llave, unidadRevisada: publicador.ultimaRevision
    }
    fs.mkdirSync(cfg.dir, { recursive: true })
    const tmp = r.estado + '.tmp'
    fs.writeFileSync(tmp, JSON.stringify(datos, null, 2), { mode: 0o600 })
    fs.renameSync(tmp, r.estado)
  }
  const alActualizar = () => ingesta.despertar()
  registro.base.on('update', alActualizar)

  return {
    registro, ingesta, publicador, emparejador, red,
    llaveUnidad: publicador.llave,
    grupo: registro.clave,
    invitaciones: () => cargarInvitaciones(cfg.dir),
    async iniciar () {
      await emparejador.iniciar()
      ingesta.iniciar()
      publicador.iniciar()
      guardarEstado()
      temporizador = setInterval(() => { try { guardarEstado() } catch {} }, 5000)
      temporizador.unref?.()
      log.info(`Nodo central en marcha. Grupo ${registro.clave}. Unidad ${publicador.llave}.`)
    },
    guardarEstado,
    async cerrar () {
      clearInterval(temporizador)
      registro.base.off('update', alActualizar)
      await ingesta.detener()
      await emparejador.cerrar()
      await publicador.cerrar()
      await red.cerrar()
      try { guardarEstado(false) } catch {}
      await registro.cerrar()
    }
  }
}

module.exports = { crearNodo, iniciarGrupo, leerEstado, procesoVivo, rutas }
