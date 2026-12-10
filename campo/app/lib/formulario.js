'use strict'
// Del formulario de visita al registro de visita (FR-043) y de los errores de validación a los campos.
const b4a = require('b4a')
const sodium = require('sodium-universal')
const { validarVisita } = require('nucleo-campo')

function uuidV4 () {
  const b = b4a.alloc(16)
  sodium.randombytes_buf(b)
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = b4a.toString(b, 'hex')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

/** «4,6097» o «4.6097» -> número; vacío -> undefined; texto no numérico se deja tal cual para que la validación lo rechace. */
function aNumero (x) {
  if (x === undefined || x === null) return undefined
  const t = String(x).trim().replace(',', '.')
  if (t === '') return undefined
  return /^[-+]?\d+(\.\d+)?$/.test(t) ? Number(t) : t
}

function limpiar (obj) {
  for (const k of Object.keys(obj)) if (obj[k] === undefined || obj[k] === null || obj[k] === '') delete obj[k]
  return obj
}

/**
 * Arma la visita a partir de los valores del formulario.
 * @param {object} valores campos del formulario (texto): material_predominante, estado_estructural, tipo_ocupacion,
 *   estado_seguimiento, latitud, longitud, observaciones, foto (base64 o undefined = conservar la anterior)
 * @param {object} ctx { id_inmueble, tecnico, previa?: visita anterior (edición), ahora?: () => Date }
 */
function construirVisita (valores, ctx) {
  const ahora = (ctx.ahora ? ctx.ahora() : new Date()).toISOString()
  const previa = ctx.previa || null
  const visita = {
    id_visita: previa ? previa.id_visita : uuidV4(),
    version: previa ? previa.version + 1 : 1,
    id_inmueble: previa ? previa.id_inmueble : ctx.id_inmueble,
    tecnico: ctx.tecnico,
    fecha_hora: ahora,
    latitud: aNumero(valores.latitud),
    longitud: aNumero(valores.longitud),
    material_predominante: valores.material_predominante,
    estado_estructural: valores.estado_estructural,
    tipo_ocupacion: valores.tipo_ocupacion,
    estado_seguimiento: valores.estado_seguimiento,
    observaciones: typeof valores.observaciones === 'string' ? valores.observaciones.trim() : valores.observaciones,
    foto: valores.quitarFoto ? undefined : (valores.foto || (previa && previa.foto))
  }
  return limpiar(visita)
}

/** Agrupa los mensajes de validación por campo: {campo: [mensajes]}; lo que no es de un campo va en `_general`. */
function erroresPorCampo (errores) {
  const salida = {}
  for (const e of errores) {
    const m = /«([a-z_]+)»/.exec(e)
    const campo = m ? m[1] : '_general'
    ;(salida[campo] = salida[campo] || []).push(e)
  }
  return salida
}

/** Valida con `nucleo` (listas cerradas incluidas). @returns {{ok, errores, porCampo}} */
function validarFormulario (visita, listas) {
  const r = validarVisita(visita, listas)
  return { ok: r.ok, errores: r.errores, porCampo: erroresPorCampo(r.errores) }
}

module.exports = { construirVisita, erroresPorCampo, validarFormulario, aNumero, uuidV4 }
