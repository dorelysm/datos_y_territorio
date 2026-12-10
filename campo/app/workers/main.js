// Worker de Bare de la app de campo. Parte de https://github.com/holepunchto/hello-pear-worker v1.2.0
// (actualizador pear://) y añade la capa P2P: `lib/servicio.js` usa `nucleo-campo` (Autobase + Hyperbee).
// Protocolo por la tubería (texto UTF-8): "rpc <json>" renderer->worker y worker->renderer, "evt <json>" eventos.

const PearRuntime = require('pear-runtime') // pear-runtime on desktop; pear-mobile on mobile
const Hyperswarm = require('hyperswarm')
const Corestore = require('corestore')
const goodbye = require('graceful-goodbye')
const FramedStream = require('framed-stream')
const path = require('bare-path')
const dir = require('bare-storage')
const { isBareKit } = require('which-runtime')
const { Servicio } = require('../lib/servicio')

// mobile doesn't have the executable path (argv[0])
// and the worker entry path (argv[1]) in the workers argv‘s
// ... to reuse the same worker in all platforms this logic is needed
const argv = (index) => Bare.argv[index + (isBareKit ? 0 : 2)]

const updaterConfig = {
  updates: argv(0) !== 'false',
  version: argv(1),
  upgrade: argv(2),
  name: argv(3),
  dir: argv(4) || dir.persistent(), // argv[4] is undefined in mobile
  app: argv(5) // argv[5] is undefined in mobile
}

const pipe = new FramedStream(Bare.IPC)
const store = new Corestore(path.join(updaterConfig.dir, 'pear-runtime', 'corestore'))
const swarm = new Hyperswarm()
const pear = new PearRuntime({ ...updaterConfig, swarm, store })

pear.updater.on('error', (err) => pipe.write('updater-error ' + err.message))

if (updaterConfig.updates !== false) {
  swarm.on('connection', (connection) => store.replicate(connection))
  swarm.join(pear.updater.drive.core.discoveryKey, {
    client: true,
    server: false
  })
}

pear.updater.on('update-scheduled', (delay) => pipe.write('update-scheduled ' + delay))
pear.updater.on('updating', () => pipe.write('updating'))
pear.updater.on('updated', () => pipe.write('updated'))
pear.on('minver-required', () => pipe.write('minver-required')) // for mobile store update notification

// ---- Capa de la app de campo ----
const servicio = new Servicio({ dir: path.join(updaterConfig.dir, 'app-storage'), version: updaterConfig.version })

const operaciones = {
  estado: () => servicio.estado(),
  crearBoveda: (a) => servicio.crearBoveda(a.frase, a.confirmacion),
  abrirBoveda: (a) => servicio.abrirBoveda(a.frase),
  emparejar: (a) => servicio.emparejar(a.invitacion),
  leerLista: () => servicio.leerLista(),
  guardarLista: (a) => servicio.guardarListaDescargada(a.lista),
  guardarAjustes: (a) => servicio.guardarAjustes(a),
  visitas: () => servicio.visitas(),
  visita: (a) => servicio.visita(a.id),
  versiones: (a) => servicio.versiones(a.id),
  guardarVisita: (a) => servicio.guardarVisita(a.valores)
}

async function atenderRpc(texto) {
  let id = null
  try {
    const m = JSON.parse(texto)
    id = m.id
    const op = operaciones[m.op]
    if (!op) throw new Error('Operación desconocida.')
    const resultado = await op(m.args || {})
    pipe.write('rpc ' + JSON.stringify({ id, ok: true, resultado }))
  } catch (err) {
    // El mensaje de error es de la app (en español); nunca incluye la frase de paso.
    pipe.write('rpc ' + JSON.stringify({ id, ok: false, error: String(err && err.message ? err.message : err) }))
  }
}

// Cada 3 s se informa el número de pares conectados mientras la bóveda está abierta.
let ultimoPares = -1
const temporizador = setInterval(() => {
  if (!servicio.abierto) return
  const pares = servicio.estado().pares
  if (pares !== ultimoPares) {
    ultimoPares = pares
    pipe.write('evt ' + JSON.stringify({ evento: 'pares', pares }))
  }
}, 3000)

goodbye(async () => {
  clearInterval(temporizador)
  await servicio.cerrar()
  await swarm.destroy()
  await pear.close()
  await store.close()
})

pipe.on('data', async (data) => {
  const message = data.toString()
  if (message.startsWith('rpc ')) return atenderRpc(message.slice(4))
  if (message !== 'pear:applyUpdate') {
    pipe.write('unknown-message ' + message.slice(0, 40))
    return
  }

  try {
    await pear.ready()
    await pear.updater.applyUpdate()
    pipe.write('pear:updateApplied')
  } catch (err) {
    pipe.write('pear:updateFailed ' + err.message)
  }
})

pipe.write('worker-listo')
