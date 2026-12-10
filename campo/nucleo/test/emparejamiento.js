'use strict'
const test = require('brittle')
const createTestnet = require('hyperdht/testnet')
const { crearRegistro, claveEscritorPrevia } = require('../registro')
const { crearInvitacion, unirse } = require('../emparejamiento')
const { conectarRed } = require('../red')
const { visita, LISTAS, llaveGrupo, esperar, dormir } = require('./ayudas')

async function preparar (t, opciones = {}) {
  const testnet = await createTestnet(3)
  const encryptionKey = llaveGrupo()
  const raiz = await crearRegistro({ almacen: await t.tmp(), encryptionKey, listas: LISTAS, ackInterval: 300 })
  const redRaiz = await conectarRed(raiz, { bootstrap: testnet.bootstrap })
  const inv = await crearInvitacion(raiz, { bootstrap: testnet.bootstrap, ...opciones })
  t.teardown(async () => {
    await inv.cerrar(); await redRaiz.cerrar(); await raiz.cerrar(); await testnet.destroy()
  })
  return { testnet, encryptionKey, raiz, inv }
}

test('emparejamiento de extremo a extremo por la red de pruebas', async (t) => {
  const { testnet, encryptionKey, raiz, inv } = await preparar(t)
  t.is(typeof inv.invitacion, 'string')
  t.ok(inv.expira > Date.now() + 23 * 3600 * 1000, 'vigencia de 24 h')

  const almacen = await t.tmp()
  const claveEscritor = await claveEscritorPrevia(almacen)
  const { bootstrap, encryptionKey: llaveRecibida } = await unirse(inv.invitacion, {
    claveEscritor, bootstrap: testnet.bootstrap, tiempoMs: 60000
  })
  t.is(bootstrap, raiz.clave, 'recibe la llave de arranque')
  t.alike(llaveRecibida, encryptionKey, 'recibe la llave de grupo')
  t.ok(inv.usada())

  const tecnico = await crearRegistro({ almacen, bootstrap, encryptionKey: llaveRecibida, listas: LISTAS })
  const red = await conectarRed(tecnico, { bootstrap: testnet.bootstrap })
  t.teardown(async () => { await red.cerrar(); await tecnico.cerrar() })
  t.is(tecnico.escritorLocal, claveEscritor, 'la clave previa coincide con la del escritor')
  t.ok(await tecnico.esperarEscritura(30000), 'el técnico quedó como escritor')

  const v = visita({ observaciones: 'desde el técnico emparejado' })
  await tecnico.agregarVisita(v)
  t.ok(await esperar(async () => {
    await raiz.actualizar()
    const x = await raiz.visita(v.id_visita)
    return x && x.observaciones === v.observaciones
  }, 40000), 'el indexador ve la visita')
  t.ok(await esperar(async () => (await tecnico.pendientesDeSincronizar()) === 0, 30000), 'ya no está pendiente')
})

test('la invitación es de un solo uso', async (t) => {
  const { testnet, inv } = await preparar(t)
  const a = await t.tmp(); const b = await t.tmp()
  await unirse(inv.invitacion, { claveEscritor: await claveEscritorPrevia(a), bootstrap: testnet.bootstrap, tiempoMs: 60000 })
  await t.exception(
    unirse(inv.invitacion, { claveEscritor: await claveEscritorPrevia(b), bootstrap: testnet.bootstrap, tiempoMs: 6000 }),
    /emparejamiento/
  )
})

test('una invitación vencida se rechaza', async (t) => {
  const { testnet, inv } = await preparar(t, { vigenciaMs: 50 })
  await dormir(200)
  const a = await t.tmp()
  await t.exception(
    unirse(inv.invitacion, { claveEscritor: await claveEscritorPrevia(a), bootstrap: testnet.bootstrap, tiempoMs: 6000 }),
    /emparejamiento/
  )
  t.absent(inv.usada())
})

test('una invitación mal formada se rechaza', async (t) => {
  await t.exception(unirse('!!!no es una invitación!!!', { claveEscritor: 'aa'.repeat(32), tiempoMs: 1000 }), /invitación/)
})
