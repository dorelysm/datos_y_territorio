'use strict'
// Esquema y validación del registro de visita (FR-043, DR-004).
const b4a = require('b4a')
const sodium = require('sodium-universal')

const ESTADOS_SEGUIMIENTO = ['identificado', 'visitado', 'en intervención', 'resuelto', 'pendiente de concepto técnico']
const LISTAS_CERRADAS = ['material_predominante', 'estado_estructural', 'tipo_ocupacion']
const OBLIGATORIOS = ['id_visita', 'version', 'id_inmueble', 'tecnico', 'fecha_hora', 'latitud', 'longitud',
  'material_predominante', 'estado_estructural', 'tipo_ocupacion', 'estado_seguimiento']
const PERMITIDOS = new Set([...OBLIGATORIOS, 'observaciones', 'foto'])
const MAX_OBSERVACIONES = 1000
const MAX_FOTO_BYTES = 300 * 1024
// Caja aproximada de Colombia (incluye islas).
const LIMITES = { latMin: -4.3, latMax: 13.5, lonMin: -81.8, lonMax: -66.8 }

const RE_UUID4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
const RE_FECHA = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,3})?Z$/
const RE_BASE64 = /^[A-Za-z0-9+/]+={0,2}$/

const esTexto = (x) => typeof x === 'string' && x.trim().length > 0

/**
 * Valida una visita. `listas` = { material_predominante, estado_estructural, tipo_ocupacion }
 * (arreglos, como los devuelve `GET /api/campo/mi-lista`); si es null no se revisan las listas cerradas.
 * @returns {{ok: boolean, errores: string[]}}
 */
function validarVisita (v, listas = null) {
  const errores = []
  if (v === null || typeof v !== 'object' || Array.isArray(v)) {
    return { ok: false, errores: ['La visita debe ser un objeto.'] }
  }
  for (const c of OBLIGATORIOS) {
    if (v[c] === undefined || v[c] === null || v[c] === '') errores.push(`Falta el campo obligatorio «${c}».`)
  }
  for (const c of Object.keys(v)) {
    if (!PERMITIDOS.has(c)) errores.push(`Campo no permitido: «${c}».`)
  }
  const presente = (c) => v[c] !== undefined && v[c] !== null && v[c] !== ''

  if (presente('id_visita') && !(typeof v.id_visita === 'string' && RE_UUID4.test(v.id_visita))) {
    errores.push('«id_visita» debe ser un UUID v4.')
  }
  if (presente('version') && !(Number.isInteger(v.version) && v.version >= 1)) {
    errores.push('«version» debe ser un entero mayor o igual a 1.')
  }
  for (const c of ['id_inmueble', 'tecnico']) {
    if (presente(c) && !esTexto(v[c])) errores.push(`«${c}» debe ser un texto no vacío.`)
  }
  if (presente('fecha_hora') &&
      !(typeof v.fecha_hora === 'string' && RE_FECHA.test(v.fecha_hora) && !Number.isNaN(Date.parse(v.fecha_hora)))) {
    errores.push('«fecha_hora» debe estar en formato ISO 8601 UTC terminado en Z.')
  }
  if (presente('latitud') &&
      !(Number.isFinite(v.latitud) && v.latitud >= LIMITES.latMin && v.latitud <= LIMITES.latMax)) {
    errores.push('«latitud» debe ser un número dentro de Colombia.')
  }
  if (presente('longitud') &&
      !(Number.isFinite(v.longitud) && v.longitud >= LIMITES.lonMin && v.longitud <= LIMITES.lonMax)) {
    errores.push('«longitud» debe ser un número dentro de Colombia.')
  }
  for (const c of LISTAS_CERRADAS) {
    if (!presente(c)) continue
    if (!esTexto(v[c])) errores.push(`«${c}» debe ser un texto.`)
    else if (listas && Array.isArray(listas[c]) && !listas[c].includes(v[c])) {
      errores.push(`«${c}» tiene el valor «${v[c]}», que no está en la lista permitida.`)
    }
  }
  if (presente('estado_seguimiento') && !ESTADOS_SEGUIMIENTO.includes(v.estado_seguimiento)) {
    errores.push(`«estado_seguimiento» debe ser uno de: ${ESTADOS_SEGUIMIENTO.join(', ')}.`)
  }
  if (v.observaciones !== undefined && v.observaciones !== null) {
    if (typeof v.observaciones !== 'string') errores.push('«observaciones» debe ser un texto.')
    else if (v.observaciones.length > MAX_OBSERVACIONES) {
      errores.push(`«observaciones» supera los ${MAX_OBSERVACIONES} caracteres.`)
    }
  }
  if (v.foto !== undefined && v.foto !== null) errores.push(...validarFoto(v.foto))
  return { ok: errores.length === 0, errores }
}

function validarFoto (foto) {
  if (typeof foto !== 'string' || foto.length === 0 || foto.length % 4 !== 0 || !RE_BASE64.test(foto)) {
    return ['«foto» debe ser una imagen JPEG en base64.']
  }
  const relleno = foto.endsWith('==') ? 2 : foto.endsWith('=') ? 1 : 0
  const bytes = (foto.length / 4) * 3 - relleno
  if (bytes > MAX_FOTO_BYTES) return [`«foto» supera los ${MAX_FOTO_BYTES / 1024} KB permitidos.`]
  const cabecera = b4a.from(foto.slice(0, 8), 'base64')
  if (!(cabecera[0] === 0xff && cabecera[1] === 0xd8 && cabecera[2] === 0xff)) {
    return ['«foto» debe ser una imagen JPEG en base64.']
  }
  return []
}

/** SHA-256 en hexadecimal de la foto (el texto base64 decodificado a bytes). */
function huellaFoto (foto) {
  const datos = b4a.from(foto, 'base64')
  const salida = b4a.alloc(32)
  sodium.crypto_hash_sha256(salida, datos)
  return b4a.toString(salida, 'hex')
}

module.exports = { ESTADOS_SEGUIMIENTO, LISTAS_CERRADAS, OBLIGATORIOS, MAX_OBSERVACIONES, MAX_FOTO_BYTES, LIMITES, validarVisita, huellaFoto }
