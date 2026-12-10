'use strict'
const crypto = require('crypto')
const { crearRegistro } = require('../../registro')

const LISTAS = {
  material_predominante: ['mampostería', 'madera', 'concreto'],
  estado_estructural: ['bueno', 'regular', 'malo'],
  tipo_ocupacion: ['vivienda', 'comercio']
}

function visita (extra = {}) {
  return {
    id_visita: crypto.randomUUID(),
    version: 1,
    id_inmueble: 'INM-00001',
    tecnico: 'tecnico1',
    fecha_hora: '2026-12-01T10:00:00Z',
    latitud: 4.65,
    longitud: -74.1,
    material_predominante: 'madera',
    estado_estructural: 'regular',
    tipo_ocupacion: 'vivienda',
    estado_seguimiento: 'visitado',
    observaciones: 'Grietas en el muro norte.',
    ...extra
  }
}

const llaveGrupo = () => crypto.randomBytes(32)
const dormir = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Espera hasta que `fn` devuelva verdadero (se evalúa cada 100 ms). */
async function esperar (fn, ms = 20000) {
  const fin = Date.now() + ms
  while (Date.now() < fin) {
    try { if (await fn()) return true } catch {}
    await dormir(100)
  }
  return false
}

/** Conecta dos registros con streams directos. Devuelve una función para cortar la conexión. */
function conectar (a, b) {
  const s1 = a.replicar(true)
  const s2 = b.replicar(false)
  s1.on('error', () => {})
  s2.on('error', () => {})
  s1.pipe(s2).pipe(s1)
  return () => { s1.destroy(); s2.destroy() }
}

/** Crea el registro raíz (indexador) y n pares agregados como escritores, todos con almacenes en `t.tmp()`. */
async function crearGrupo (t, n, opciones = {}) {
  const encryptionKey = llaveGrupo()
  const raiz = await crearRegistro({ almacen: await t.tmp(), encryptionKey, listas: LISTAS, ...opciones })
  const pares = []
  for (let i = 0; i < n; i++) {
    pares.push(await crearRegistro({ almacen: await t.tmp(), bootstrap: raiz.clave, encryptionKey, listas: LISTAS }))
  }
  return { raiz, pares, encryptionKey }
}

async function todosConvergen (registros, n) {
  return esperar(async () => {
    for (const r of registros) {
      await r.actualizar()
      if ((await r.listarActuales()).length !== n) return false
    }
    return true
  })
}

module.exports = { LISTAS, visita, llaveGrupo, dormir, esperar, conectar, crearGrupo, todosConvergen }
