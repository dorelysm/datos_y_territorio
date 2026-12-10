#!/usr/bin/env node
'use strict'
// Técnico simulado (solo pruebas manuales): se empareja con una invitación, agrega una visita y espera
// a que el indexador la confirme.
//   node scripts/tecnico-simulado.js --invitacion <texto> --inmueble INM-00001 \
//        --material <v> --estructural <v> --ocupacion <v> [--tecnico tecnico1] [--dir <carpeta>] [--bootstrap host:puerto]
const crypto = require('crypto')
const fs = require('fs')
const os = require('os')
const path = require('path')
const { crearRegistro, claveEscritorPrevia, unirse, conectarRed } = require('nucleo-campo')

function leerArgs (argv) {
  const o = {}
  for (let i = 0; i < argv.length; i += 2) {
    if (!argv[i].startsWith('--') || argv[i + 1] === undefined) throw new Error(`Argumento inválido: ${argv[i]}`)
    o[argv[i].slice(2)] = argv[i + 1]
  }
  return o
}

async function principal () {
  const a = leerArgs(process.argv.slice(2))
  for (const c of ['invitacion', 'inmueble', 'material', 'estructural', 'ocupacion']) if (!a[c]) throw new Error(`Falta --${c}`)
  const almacen = a.dir || fs.mkdtempSync(path.join(os.tmpdir(), 'tecnico-sim-'))
  const bootstrap = a.bootstrap ? [a.bootstrap] : undefined // DHT de pruebas; por defecto, la red pública
  const claveEscritor = await claveEscritorPrevia(almacen)
  console.log('Emparejando...')
  const r = await unirse(a.invitacion, { claveEscritor, bootstrap, tiempoMs: 120000 })
  const registro = await crearRegistro({ almacen, bootstrap: r.bootstrap, encryptionKey: r.encryptionKey })
  const red = await conectarRed(registro, { bootstrap })
  if (!(await registro.esperarEscritura(120000))) throw new Error('No se obtuvo permiso de escritura.')
  const v = {
    id_visita: crypto.randomUUID(), version: 1, id_inmueble: a.inmueble, tecnico: a.tecnico || 'tecnico1',
    fecha_hora: new Date().toISOString().replace(/\.\d+Z$/, 'Z'), latitud: 10.4, longitud: -75.5,
    material_predominante: a.material, estado_estructural: a.estructural, tipo_ocupacion: a.ocupacion,
    estado_seguimiento: 'visitado', observaciones: 'Visita simulada (prueba de extremo a extremo).'
  }
  await registro.agregarVisita(v)
  console.log(`Visita agregada: ${v.id_visita}`)
  const fin = Date.now() + 180000
  while (Date.now() < fin && (await registro.pendientesDeSincronizar()) > 0) await new Promise((x) => setTimeout(x, 500))
  console.log((await registro.pendientesDeSincronizar()) === 0 ? 'Sincronizada con el indexador.' : 'Sigue pendiente de sincronizar.')
  await red.cerrar()
  await registro.cerrar()
  console.log(`ID_VISITA=${v.id_visita}`)
}

principal().then(() => process.exit(0)).catch((e) => { console.error('Error: ' + e.message); process.exit(1) })
