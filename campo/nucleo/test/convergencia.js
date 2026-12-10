'use strict'
const test = require('brittle')
const { crearRegistro } = require('../registro')
const { visita, LISTAS, conectar, crearGrupo, todosConvergen, esperar } = require('./ayudas')

test('dos pares convergen sin duplicados (FR-044)', async (t) => {
  const { raiz, pares: [b] } = await crearGrupo(t, 1)
  t.teardown(async () => { await raiz.cerrar(); await b.cerrar() })
  const corta = conectar(raiz, b)
  t.teardown(corta)
  await raiz.agregarEscritor(b.escritorLocal)
  t.ok(await b.esperarEscritura(15000), 'b es escritor')

  await raiz.agregarVisita(visita({ id_inmueble: 'A1' }))
  await b.agregarVisita(visita({ id_inmueble: 'B1' }))
  await b.agregarVisita(visita({ id_inmueble: 'B2' }))
  t.ok(await todosConvergen([raiz, b], 3))
  const ids = (await raiz.listarActuales()).map((v) => v.id_inmueble).sort()
  t.alike(ids, ['A1', 'B1', 'B2'])
  t.alike(await b.listarActuales(), await raiz.listarActuales(), 'misma vista')
})

test('tres pares convergen y reenviar la misma operación no duplica', async (t) => {
  const { raiz, pares: [b, c] } = await crearGrupo(t, 2)
  t.teardown(async () => { await raiz.cerrar(); await b.cerrar(); await c.cerrar() })
  t.teardown(conectar(raiz, b))
  t.teardown(conectar(raiz, c))
  t.teardown(conectar(b, c))
  await raiz.agregarEscritor(b.escritorLocal)
  await raiz.agregarEscritor(c.escritorLocal)
  t.ok(await b.esperarEscritura(15000))
  t.ok(await c.esperarEscritura(15000))

  const repetida = visita({ id_inmueble: 'REP' })
  await b.agregarVisita(repetida)
  await b.agregarVisita(repetida) // misma operación reenviada por el mismo par
  await c.agregarVisita(repetida) // y por otro par
  await raiz.agregarVisita(visita({ id_inmueble: 'R1' }))
  await c.agregarVisita(visita({ id_inmueble: 'C1' }))

  t.ok(await todosConvergen([raiz, b, c], 3))
  for (const r of [raiz, b, c]) {
    t.is((await r.versiones(repetida.id_visita)).length, 1, 'una sola versión')
  }
  t.alike(await b.listarActuales(), await c.listarActuales())
  t.alike(await raiz.listarActuales(), await c.listarActuales())
})

test('una edición conserva la versión anterior (DR-004)', async (t) => {
  const { raiz, pares: [b] } = await crearGrupo(t, 1)
  t.teardown(async () => { await raiz.cerrar(); await b.cerrar() })
  t.teardown(conectar(raiz, b))
  await raiz.agregarEscritor(b.escritorLocal)
  t.ok(await b.esperarEscritura(15000))

  const v1 = visita({ observaciones: 'primera' })
  await b.agregarVisita(v1)
  await b.editarVisita({ ...v1, observaciones: 'corregida', estado_estructural: 'malo' })
  const vs = await b.versiones(v1.id_visita)
  t.is(vs.length, 2)
  t.is(vs[0].observaciones, 'primera')
  t.is(vs[1].version, 2)
  t.is((await b.visita(v1.id_visita)).observaciones, 'corregida')
  t.ok(await esperar(async () => { await raiz.actualizar(); return (await raiz.versiones(v1.id_visita)).length === 2 }))
  t.is((await raiz.visita(v1.id_visita)).version, 2)
  t.is((await raiz.listarActuales()).length, 1)
  await t.exception(b.editarVisita(visita()), /No existe/)
})

test('10 visitas sin conexión sobreviven al reinicio y se sincronizan (NFR-013)', async (t) => {
  const { raiz, pares: [b], encryptionKey } = await crearGrupo(t, 1)
  t.teardown(async () => { await raiz.cerrar() })
  const corta = conectar(raiz, b)
  await raiz.agregarEscritor(b.escritorLocal)
  t.ok(await b.esperarEscritura(15000))
  await b.agregarVisita(visita({ id_inmueble: 'PRE' }))
  t.ok(await esperar(async () => (await b.pendientesDeSincronizar()) === 0), 'conectado: nada pendiente')
  corta()

  for (let i = 0; i < 10; i++) await b.agregarVisita(visita({ id_inmueble: `OFF-${i}` }))
  t.is(await b.pendientesDeSincronizar(), 10)
  const almacen = b.almacen
  await b.cerrar()

  const b2 = await crearRegistro({ almacen, bootstrap: raiz.clave, encryptionKey, listas: LISTAS })
  t.teardown(async () => { await b2.cerrar() })
  t.is((await b2.listarActuales()).length, 11, 'las visitas sobreviven al reinicio')
  t.is(await b2.pendientesDeSincronizar(), 10, 'siguen pendientes tras reiniciar')

  t.teardown(conectar(raiz, b2))
  t.ok(await todosConvergen([raiz, b2], 11))
  t.ok(await esperar(async () => (await b2.pendientesDeSincronizar()) === 0, 30000), 'pendientes llegan a 0')
})
