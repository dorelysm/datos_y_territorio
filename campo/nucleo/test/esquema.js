'use strict'
const test = require('brittle')
const { validarVisita, huellaFoto } = require('../esquema')
const { visita, LISTAS } = require('./ayudas')

const jpeg = (bytes) => {
  const b = Buffer.alloc(bytes, 1)
  b[0] = 0xff; b[1] = 0xd8; b[2] = 0xff
  return b.toString('base64')
}

test('visita válida', (t) => {
  const r = validarVisita(visita(), LISTAS)
  t.ok(r.ok)
  t.alike(r.errores, [])
})

test('faltan campos obligatorios: el mensaje los nombra (FR-043)', (t) => {
  const v = visita()
  delete v.id_inmueble
  delete v.latitud
  const r = validarVisita(v, LISTAS)
  t.absent(r.ok)
  t.ok(r.errores.some((e) => e.includes('id_inmueble') && e.includes('obligatorio')))
  t.ok(r.errores.some((e) => e.includes('latitud') && e.includes('obligatorio')))
})

test('valor fuera de las listas cerradas', (t) => {
  const r = validarVisita(visita({ material_predominante: 'cartón' }), LISTAS)
  t.absent(r.ok)
  t.ok(r.errores[0].includes('material_predominante'))
  t.ok(validarVisita(visita({ material_predominante: 'cartón' }), null).ok, 'sin listas no se revisa')
})

test('foto: válida, demasiado grande y no JPEG', (t) => {
  t.ok(validarVisita(visita({ foto: jpeg(1000) }), LISTAS).ok)
  const grande = validarVisita(visita({ foto: jpeg(300 * 1024 + 1) }), LISTAS)
  t.absent(grande.ok)
  t.ok(grande.errores[0].includes('300 KB'))
  t.ok(validarVisita(visita({ foto: jpeg(300 * 1024) }), LISTAS).ok, 'justo en el límite')
  t.absent(validarVisita(visita({ foto: Buffer.from('hola mundo!').toString('base64') }), LISTAS).ok)
  t.is(huellaFoto(jpeg(10)).length, 64)
  t.is(huellaFoto(jpeg(10)), huellaFoto(jpeg(10)))
})

test('campos extra rechazados', (t) => {
  const r = validarVisita(visita({ intruso: 1 }), LISTAS)
  t.absent(r.ok)
  t.ok(r.errores[0].includes('intruso'))
})

test('formatos: uuid, versión, fecha, coordenadas, estado, observaciones', (t) => {
  t.absent(validarVisita(visita({ id_visita: 'no-es-uuid' }), LISTAS).ok)
  t.absent(validarVisita(visita({ version: 0 }), LISTAS).ok)
  t.absent(validarVisita(visita({ version: 1.5 }), LISTAS).ok)
  t.absent(validarVisita(visita({ fecha_hora: '2026-12-01T10:00:00' }), LISTAS).ok, 'sin Z')
  t.absent(validarVisita(visita({ fecha_hora: '2026-13-45T10:00:00Z' }), LISTAS).ok)
  t.absent(validarVisita(visita({ latitud: 40.7 }), LISTAS).ok)
  t.absent(validarVisita(visita({ longitud: '-74' }), LISTAS).ok)
  t.absent(validarVisita(visita({ estado_seguimiento: 'otro' }), LISTAS).ok)
  t.absent(validarVisita(visita({ observaciones: 'x'.repeat(1001) }), LISTAS).ok)
  t.ok(validarVisita(visita({ observaciones: 'x'.repeat(1000) }), LISTAS).ok)
  t.absent(validarVisita(null, LISTAS).ok)
})
