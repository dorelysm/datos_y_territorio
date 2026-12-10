'use strict'
const test = require('brittle')
const fs = require('fs')
const path = require('path')
const b4a = require('b4a')
const { crearRegistro } = require('../registro')
const { crearBoveda, abrirBoveda, guardarBootstrap } = require('../llaves')
const { visita, LISTAS, conectar, crearGrupo, llaveGrupo, esperar, dormir } = require('./ayudas')

const RAPIDO = { opslimit: 2, memlimit: 8 * 1024 * 1024 } // solo pruebas

function archivos (dir) {
  const salida = []
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name)
    if (e.isDirectory()) salida.push(...archivos(p))
    else salida.push(p)
  }
  return salida
}

function aparece (dir, aguja) {
  const a = typeof aguja === 'string' ? Buffer.from(aguja, 'utf-8') : Buffer.from(aguja)
  return archivos(dir).filter((f) => fs.readFileSync(f).includes(a))
}

test('bóveda: abre con la frase correcta y rechaza la incorrecta', async (t) => {
  const dir = await t.tmp()
  const creada = crearBoveda(dir, 'frase de prueba larga', RAPIDO)
  const abierta = abrirBoveda(dir, 'frase de prueba larga')
  t.alike(abierta.primaryKey, creada.primaryKey)
  t.alike(abierta.encryptionKey, creada.encryptionKey)
  t.is(abierta.bootstrap, null)
  t.exception(() => abrirBoveda(dir, 'otra frase distinta'), /Frase de paso incorrecta/)
  t.exception(() => crearBoveda(dir, 'frase de prueba larga', RAPIDO), /Ya existe/)
  t.exception(() => crearBoveda(await_tmp(), 'corta'), /al menos 8/)
  const crudo = fs.readFileSync(path.join(dir, 'boveda.json'), 'utf-8')
  t.absent(crudo.includes(b4a.toString(creada.encryptionKey, 'hex')), 'la llave no está en claro')
  guardarBootstrap(dir, 'frase de prueba larga', 'ab'.repeat(32))
  t.is(abrirBoveda(dir, 'frase de prueba larga').bootstrap, 'ab'.repeat(32))
})

function await_tmp () { return path.join(require('os').tmpdir(), 'no-se-crea-' + Date.now()) }

test('bóveda con parámetros Argon2id por defecto (moderate)', async (t) => {
  const dir = await t.tmp()
  crearBoveda(dir, 'frase de prueba larga')
  const f = JSON.parse(fs.readFileSync(path.join(dir, 'boveda.json'), 'utf-8'))
  t.is(f.kdf, 'argon2id13')
  t.ok(f.memlimit >= 64 * 1024 * 1024, 'memoria moderada o mayor')
  t.ok(abrirBoveda(dir, 'frase de prueba larga').primaryKey)
})

test('carpeta copiada: ilegible sin la frase y sin texto en claro (NFR-019)', async (t) => {
  const dir = await t.tmp()
  const SECRETO = 'OBSERVACION-RESERVADA-Q7Z-hogar-vulnerable'
  const frase = 'frase de prueba larga'
  const llaves = crearBoveda(dir, frase, RAPIDO)
  const almacen = path.join(dir, 'almacen')
  const abrir = (ruta, l, bootstrap) => crearRegistro({
    almacen: ruta, bootstrap, encryptionKey: l.encryptionKey, primaryKey: l.primaryKey,
    llaveEnvoltura: l.llaveEnvoltura, listas: LISTAS, ackInterval: 200
  })
  const r = await abrir(almacen, llaves)
  const v = visita({ observaciones: SECRETO })
  await r.agregarVisita(v)
  const bootstrap = r.clave
  guardarBootstrap(dir, frase, bootstrap)
  await r.cerrar()

  // Nada legible en disco: ni la observación ni las llaves de grupo (en bruto o en hex).
  t.alike(aparece(dir, SECRETO), [], 'observación no aparece en archivos')
  t.alike(aparece(dir, 'Grietas'), [], 'ninguna otra observación')
  t.alike(aparece(dir, llaves.encryptionKey), [], 'encryptionKey no aparece en bruto')
  t.alike(aparece(dir, b4a.toString(llaves.encryptionKey, 'hex')), [], 'ni en hex')
  t.alike(aparece(dir, llaves.llaveEnvoltura), [], 'ni la llave de envoltura')

  // Control positivo: con la bóveda abierta se reabre y se lee.
  const abierta = abrirBoveda(dir, frase)
  const r2 = await abrir(almacen, abierta, abierta.bootstrap)
  t.is((await r2.visita(v.id_visita)).observaciones, SECRETO)
  await r2.cerrar()

  // Copia de la carpeta a otro equipo: sin la frase no hay llaves.
  const copia = await t.tmp()
  fs.cpSync(dir, copia, { recursive: true })
  t.exception(() => abrirBoveda(copia, 'no la conozco 123'), /Frase de paso incorrecta/)
  // Con llaves inventadas, el almacén copiado no se descifra.
  const falsas = { encryptionKey: llaveGrupo(), primaryKey: llaveGrupo(), llaveEnvoltura: llaveGrupo() }
  await t.exception(abrir(path.join(copia, 'almacen'), falsas, bootstrap))
  // Sin la llave de envoltura (solo con la llave de grupo real), tampoco.
  await t.exception(abrir(path.join(copia, 'almacen'), { ...abierta, llaveEnvoltura: llaveGrupo() }, bootstrap))
})

test('un par no emparejado no puede escribir ni leer', async (t) => {
  const { raiz, pares: [b, intruso], encryptionKey } = await crearGrupo(t, 2)
  const ajeno = await crearRegistro({
    almacen: await t.tmp(), bootstrap: raiz.clave, encryptionKey: llaveGrupo(), listas: LISTAS
  }).catch((e) => e)
  t.teardown(async () => {
    await raiz.cerrar(); await b.cerrar(); await intruso.cerrar()
    if (ajeno.cerrar) await ajeno.cerrar().catch(() => {})
  })
  t.teardown(conectar(raiz, b))
  t.teardown(conectar(raiz, intruso))
  await raiz.agregarEscritor(b.escritorLocal)
  t.ok(await b.esperarEscritura(15000))

  // Tiene la llave de grupo y se conecta, pero nadie lo agregó como escritor.
  t.absent(intruso.base.writable)
  await intruso.agregarVisita(visita({ id_inmueble: 'INTRUSO' })).catch(() => {})
  await raiz.agregarVisita(visita({ id_inmueble: 'LEGITIMA' }))
  await b.agregarVisita(visita({ id_inmueble: 'DE-B' }))
  t.ok(await esperar(async () => { await raiz.actualizar(); return (await raiz.listarActuales()).length >= 2 }))
  await dormir(1500)
  await raiz.actualizar()
  const inmuebles = (await raiz.listarActuales()).map((x) => x.id_inmueble).sort()
  t.alike(inmuebles, ['DE-B', 'LEGITIMA'], 'la operación del intruso no se aplicó')

  // Con una llave de grupo equivocada no se abre o no se descifra nada.
  if (ajeno instanceof Error) t.pass('no abre con llave equivocada: ' + ajeno.message.slice(0, 60))
  else {
    t.teardown(conectar(raiz, ajeno))
    await dormir(1500)
    t.is((await ajeno.listarActuales().catch(() => [])).length, 0, 'no lee nada sin la llave de grupo')
  }
})

test('un escritor que no es indexador no puede agregar escritores', async (t) => {
  const { raiz, pares: [b, c] } = await crearGrupo(t, 2)
  t.teardown(async () => { await raiz.cerrar(); await b.cerrar(); await c.cerrar() })
  t.teardown(conectar(raiz, b))
  t.teardown(conectar(raiz, c))
  t.teardown(conectar(b, c))
  await raiz.agregarEscritor(b.escritorLocal)
  t.ok(await b.esperarEscritura(15000))
  await b.agregarEscritor(c.escritorLocal) // b no es indexador: debe ignorarse
  await dormir(2000)
  await raiz.actualizar(); await c.actualizar()
  t.absent(c.base.writable, 'c no quedó como escritor')
})
