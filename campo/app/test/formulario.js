'use strict'
const test = require('brittle')
const { construirVisita, validarFormulario, erroresPorCampo, aNumero, uuidV4 } = require('../lib/formulario')

const LISTAS = {
  material_predominante: ['concreto', 'madera'],
  estado_estructural: ['bueno', 'malo'],
  tipo_ocupacion: ['vivienda'],
  estado_seguimiento: ['visitado']
}
const VALORES = {
  material_predominante: 'concreto', estado_estructural: 'malo', tipo_ocupacion: 'vivienda', estado_seguimiento: 'visitado',
  latitud: '4,6097', longitud: '-74.0817', observaciones: '  Grietas en el muro  '
}
const AHORA = () => new Date('2026-12-09T15:30:00.000Z')

test('formulario -> visita válida (coma decimal, texto recortado, UUID v4)', (t) => {
  const v = construirVisita(VALORES, { id_inmueble: 'INM-1', tecnico: 'tecnico1', ahora: AHORA })
  t.is(v.version, 1)
  t.is(v.latitud, 4.6097)
  t.is(v.observaciones, 'Grietas en el muro')
  t.is(v.fecha_hora, '2026-12-09T15:30:00.000Z')
  t.absent('foto' in v, 'sin foto no hay campo foto')
  const r = validarFormulario(v, LISTAS)
  t.ok(r.ok, r.errores.join(' '))
})

test('edición: misma visita, versión siguiente, conserva la foto previa salvo que se quite', (t) => {
  const previa = { ...construirVisita(VALORES, { id_inmueble: 'INM-1', tecnico: 'tecnico1', ahora: AHORA }), foto: 'AAAA' }
  const e = construirVisita({ ...VALORES, estado_estructural: 'bueno' }, { tecnico: 'tecnico1', previa, ahora: AHORA })
  t.is(e.id_visita, previa.id_visita)
  t.is(e.version, 2)
  t.is(e.id_inmueble, 'INM-1')
  t.is(e.foto, 'AAAA')
  const sin = construirVisita({ ...VALORES, quitarFoto: true }, { tecnico: 'tecnico1', previa, ahora: AHORA })
  t.absent('foto' in sin)
})

test('errores por campo para mostrarlos junto a cada campo', (t) => {
  const v = construirVisita({ ...VALORES, latitud: '', longitud: 'abc', material_predominante: 'cartón', observaciones: 'x'.repeat(1001) }, { id_inmueble: 'INM-1', tecnico: 'tecnico1', ahora: AHORA })
  const r = validarFormulario(v, LISTAS)
  t.absent(r.ok)
  t.ok(r.porCampo.latitud, 'latitud faltante')
  t.ok(r.porCampo.longitud, 'longitud no numérica')
  t.ok(r.porCampo.material_predominante, 'fuera de la lista cerrada')
  t.ok(r.porCampo.observaciones, 'más de 1000 caracteres')
  t.alike(erroresPorCampo(['algo general']), { _general: ['algo general'] })
})

test('utilidades: números y UUID', (t) => {
  t.is(aNumero(' -74,5 '), -74.5)
  t.is(aNumero(''), undefined)
  t.is(aNumero('4.6x'), '4.6x', 'texto no numérico se conserva para que la validación lo rechace')
  t.not(uuidV4(), uuidV4())
  t.ok(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(uuidV4()))
})
