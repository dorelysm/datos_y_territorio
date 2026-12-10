'use strict'
const test = require('brittle')
const createTestnet = require('hyperdht/testnet')
const fs = require('fs')
const path = require('path')
const { crearRegistro, claveEscritorPrevia, unirse, conectarRed } = require('nucleo-campo')
const { crearNodo, iniciarGrupo, leerEstado } = require('../nodo')
const { crearInvitacionTecnico, cargar } = require('../invitaciones')
const { TOKEN, LISTAS, FOTO, visita, esperar, apiFalsa, capturarConsola } = require('./ayudas')

const RAPIDO = { opslimit: 2, memlimit: 8 * 1024 * 1024 } // solo pruebas
const FRASE = 'frase-de-prueba-123'

test('un técnico se empareja con una invitación y el central ingiere su visita a la API', { timeout: 150000 }, async (t) => {
  const testnet = await createTestnet(3)
  t.teardown(() => testnet.destroy())
  const api = await apiFalsa(t)
  const dir = await t.tmp()
  const logs = await capturarConsola(async () => {
    const grupo = await iniciarGrupo(dir, FRASE, { opcionesBoveda: RAPIDO })
    t.is(grupo.length, 64, 'identificador público del grupo')
    const { invitacion } = crearInvitacionTecnico(dir, grupo, { usuario: 'tecnico1' })
    const guardado = cargar(dir)
    t.is(guardado.length, 1)
    t.is(guardado[0].usuario, 'tecnico1', 'usuario ligado a la invitación')
    t.absent(JSON.stringify(guardado).includes(invitacion), 'la invitación no queda en disco')

    const nodo = await crearNodo({ dir, urlApi: api.url, token: TOKEN, frase: FRASE, refrescoMin: 60 },
      { bootstrapDht: testnet.bootstrap, intervaloIngestaMs: 100, revisarInvitacionesMs: 200 })
    await nodo.iniciar()
    t.teardown(() => nodo.cerrar())

    // Técnico: se une con la invitación
    const almacen = await t.tmp()
    const claveEscritor = await claveEscritorPrevia(almacen)
    const { bootstrap, encryptionKey } = await unirse(invitacion, { claveEscritor, bootstrap: testnet.bootstrap, tiempoMs: 60000 })
    t.is(bootstrap, grupo)
    const tecnico = await crearRegistro({ almacen, bootstrap, encryptionKey, listas: LISTAS })
    const red = await conectarRed(tecnico, { bootstrap: testnet.bootstrap })
    t.teardown(async () => { await red.cerrar(); await tecnico.cerrar() })
    t.ok(await tecnico.esperarEscritura(30000), 'el técnico es escritor')
    t.is(cargar(dir)[0].usada, true, 'la invitación quedó usada')

    const v = visita({ tecnico: 'tecnico1', foto: FOTO })
    await tecnico.agregarVisita(v)
    t.ok(await esperar(() => api.solicitudes.some((s) => s.cuerpo.visitas.some((x) => x.id_visita === v.id_visita)), 60000),
      'el central entregó la visita a la API')
    const enviada = api.solicitudes.flatMap((s) => s.cuerpo.visitas).find((x) => x.id_visita === v.id_visita)
    t.is(enviada.tiene_foto, true)
    t.absent('foto' in enviada)
    t.is(api.solicitudes[0].cabeceras['x-campo-token'], TOKEN)

    t.ok(await esperar(() => nodo.ingesta.estadisticas().ingeridas === 1, 10000))
    nodo.guardarEstado()
    const e = leerEstado(dir)
    t.is(e.visitasEnVista, 1)
    t.is(e.ingeridas, 1)
    t.is(e.pendientes, 0)
    t.is(e.llaveUnidad.length, 64)
    await nodo.cerrar()
    t.is(leerEstado(dir).enEjecucion, false)

    // Reinicio del central: no reenvía lo confirmado
    const antes = api.solicitudes.length
    const nodo2 = await crearNodo({ dir, urlApi: api.url, token: TOKEN, frase: FRASE, refrescoMin: 60 },
      { bootstrapDht: testnet.bootstrap, intervaloIngestaMs: 100 })
    await nodo2.iniciar()
    await new Promise((r) => setTimeout(r, 1500))
    t.is(api.solicitudes.length, antes, 'tras reiniciar no se reenvía')
    t.is(nodo2.ingesta.estadisticas().ingeridas, 1)
    await nodo2.cerrar()
  })
  const todo = logs.join('\n')
  t.absent(todo.includes(TOKEN), 'el token no aparece en los logs')
  t.absent(todo.includes(FRASE), 'la frase no aparece en los logs')
})

test('la invitación vencida no se atiende y una vigente exige --reemplazar para duplicarse', async (t) => {
  const dir = await t.tmp()
  const clave = 'ab'.repeat(32)
  crearInvitacionTecnico(dir, clave, { usuario: 'ana' })
  t.exception(() => crearInvitacionTecnico(dir, clave, { usuario: 'ana' }), /vigente/)
  const r = crearInvitacionTecnico(dir, clave, { usuario: 'ana', reemplazar: true })
  t.is(r.reemplazadas, 1)
  t.exception(() => crearInvitacionTecnico(dir, clave, { usuario: '../mal' }), /técnico/)
  t.is(cargar(dir).filter((e) => e.revocada).length, 1)
  t.ok(fs.existsSync(path.join(dir, 'invitaciones.json')))
})
