'use strict'
const test = require('brittle')
const fs = require('fs')
const os = require('os')
const path = require('path')
const { guardarLista, leerLista, ARCHIVO } = require('../lib/lista')

const llave = Buffer.alloc(32, 7)
const lista = { tecnico: 't1', descargada: '2026-12-09T00:00:00.000Z', inmuebles: [{ id_inmueble: 'INM-SECRETO-777', direccion_aprox: 'Calle Reservada 12' }], listas: { material_predominante: ['concreto'] } }
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'campo-lista-'))

test('la lista se guarda cifrada y se lee de vuelta', (t) => {
  const dir = tmp()
  t.is(leerLista(dir, llave), null, 'sin archivo: null')
  guardarLista(dir, llave, lista)
  const crudo = fs.readFileSync(path.join(dir, ARCHIVO))
  t.absent(crudo.includes('INM-SECRETO-777'), 'no hay texto en claro')
  t.absent(crudo.includes('Calle Reservada'), 'ni la dirección')
  t.alike(leerLista(dir, llave), lista)
})

test('otra llave o archivo alterado: error', (t) => {
  const dir = tmp()
  guardarLista(dir, llave, lista)
  t.exception(() => leerLista(dir, Buffer.alloc(32, 9)), /dañada|no corresponde/)
  const ruta = path.join(dir, ARCHIVO)
  const b = fs.readFileSync(ruta)
  b[b.length - 1] ^= 1
  fs.writeFileSync(ruta, b)
  t.exception(() => leerLista(dir, llave), /dañada|no corresponde/)
  fs.writeFileSync(ruta, Buffer.alloc(5))
  t.exception(() => leerLista(dir, llave), /dañada/)
})

test('cada guardado usa un nonce nuevo', (t) => {
  const dir = tmp()
  guardarLista(dir, llave, lista)
  const a = fs.readFileSync(path.join(dir, ARCHIVO))
  guardarLista(dir, llave, lista)
  t.unlike(a, fs.readFileSync(path.join(dir, ARCHIVO)))
})
