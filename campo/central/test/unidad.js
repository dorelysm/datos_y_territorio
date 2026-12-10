'use strict'
const test = require('brittle')
const createTestnet = require('hyperdht/testnet')
const Corestore = require('corestore')
const Hyperdrive = require('hyperdrive')
const Hyperswarm = require('hyperswarm')
const b4a = require('b4a')
const { Publicador } = require('../publicador')
const { apiFalsa, geojson, esperar, logMemoria } = require('./ayudas')

const PROHIBIDO = /jefe_hogar|menores_5|adultos_mayores|discapacidad|sisben|telefono/i

async function preparar (t) {
  const testnet = await createTestnet(3)
  const api = await apiFalsa(t)
  const log = logMemoria()
  const pub = new Publicador({ dir: await t.tmp(), urlApi: api.url, log, bootstrapDht: testnet.bootstrap })
  await pub.abrir()
  t.teardown(async () => { await pub.cerrar(); await testnet.destroy() })
  return { testnet, api, pub, log }
}

async function leerComoPar (t, testnet, llave) {
  const store = new Corestore(await t.tmp())
  const drive = new Hyperdrive(store, b4a.from(llave, 'hex'))
  await drive.ready()
  const swarm = new Hyperswarm({ bootstrap: testnet.bootstrap })
  swarm.on('connection', (c) => { c.on('error', () => {}); store.replicate(c) })
  swarm.join(drive.discoveryKey, { server: false, client: true })
  t.teardown(async () => { await swarm.destroy(); await drive.close(); await store.close() })
  await swarm.flush()
  return drive
}

test('publica las tres capas y metadata.json; un segundo par las lee pero no puede escribir', async (t) => {
  const { testnet, pub } = await preparar(t)
  const r = await pub.refrescar()
  t.alike(r.cambiados.sort(), ['/cauces.geojson', '/eventos.geojson', '/metadata.json', '/zonas.geojson'])

  const par = await leerComoPar(t, testnet, pub.llave)
  t.ok(await esperar(async () => { await par.update(); return (await par.get('/zonas.geojson')) !== null }, 30000), 'el par lee zonas.geojson')
  const zonas = JSON.parse(b4a.toString(await par.get('/zonas.geojson')))
  t.is(zonas.name, 'zonas')
  const meta = JSON.parse(b4a.toString(await par.get('/metadata.json')))
  t.is(meta.fuente, 'Fuente de prueba')
  t.is(meta.licencia, 'Licencia de prueba')
  t.is(meta.fecha, '2026-12-01')
  t.is(meta.capas.eventos.nivel_agregacion, 'eventos')

  t.absent(par.writable, 'la unidad no es escribible para el par')
  await t.exception(par.put('/zonas.geojson', b4a.from('{}')), 'el par no puede escribir')
  await t.exception(par.put('/intruso.txt', b4a.from('x')), 'ni agregar archivos')

  const nombres = []
  for await (const e of par.list('/')) {
    nombres.push(e.key)
    const contenido = b4a.toString(await par.get(e.key))
    t.absent(PROHIBIDO.test(contenido), `${e.key} no contiene campos de hogares`)
  }
  t.alike(nombres.sort(), ['/cauces.geojson', '/eventos.geojson', '/metadata.json', '/zonas.geojson'])
})

test('solo se escribe cuando el contenido cambió', async (t) => {
  const { api, pub } = await preparar(t)
  await pub.refrescar()
  const largo = pub.drive.core.length
  const r2 = await pub.refrescar()
  t.alike(r2.cambiados, [], 'sin cambios en la API no hay escrituras')
  t.is(pub.drive.core.length, largo)
  api.capas.zonas = geojson('zonas', { id_zona: 'Z9' })
  const r3 = await pub.refrescar()
  t.alike(r3.cambiados, ['/zonas.geojson'])
  t.ok(pub.drive.core.length > largo)
})

test('una capa con campos de hogares o inmuebles no se publica', async (t) => {
  const { api, pub, log } = await preparar(t)
  api.capas.zonas = geojson('zonas', { id_zona: 'Z1', jefe_hogar_sexo: 'F', menores_5: 3 })
  const r = await pub.refrescar()
  t.ok(r.errores.includes('zonas'))
  t.absent(await pub.drive.get('/zonas.geojson'), 'zonas.geojson no se escribió')
  t.ok(await pub.drive.get('/cauces.geojson'), 'las demás sí')
  t.ok(log.lineas.some((l) => l.includes('no públicas')))
  t.absent(log.lineas.join('\n').includes('"F"'), 'no se vuelca el contenido')
})

test('si la API falla se conserva lo publicado', async (t) => {
  const { api, pub } = await preparar(t)
  await pub.refrescar()
  delete api.capas.eventos // 404 en eventos
  const r = await pub.refrescar()
  t.alike(r.errores, ['eventos'])
  t.ok(await pub.drive.get('/eventos.geojson'), 'sigue la versión anterior')
  const meta = JSON.parse(b4a.toString(await pub.drive.get('/metadata.json')))
  t.ok(meta.capas.eventos, 'la metadata conserva la capa')
})
