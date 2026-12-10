#!/usr/bin/env node
'use strict'
// CLI del nodo central: node index.js <iniciar|invitar|servir|estado>
const fs = require('fs')
const { leerConfig, obtenerFrase } = require('./config')
const { crearLog } = require('./log')
const { crearNodo, iniciarGrupo, leerEstado, procesoVivo } = require('./nodo')
const { crearInvitacionTecnico, cargar: cargarInvitaciones, vigente } = require('./invitaciones')
const { abrirBoveda } = require('nucleo-campo')

const AYUDA = `Nodo central de la app de campo.

Uso: node index.js <comando>

  iniciar                          crea la bóveda y el grupo; imprime el identificador público del grupo
  invitar --tecnico <usuario>      crea una invitación de un solo uso (--horas N, por defecto 24; --reemplazar)
  servir                           atiende emparejamientos, indexa, ingiere a la API y publica la unidad
  estado                           muestra conteos y la llave de la unidad

Variables de entorno: CAMPO_URL_API, CAMPO_INGEST_TOKEN (solo servir), CAMPO_DIR (por defecto ./datos-central),
CAMPO_FRASE (frase de la bóveda; si falta se pide en la terminal), CAMPO_REFRESCO_MIN (por defecto 60).`

function opciones (args) {
  const o = {}
  for (let i = 0; i < args.length; i++) {
    const a = args[i]
    if (!a.startsWith('--')) throw new Error(`Argumento no reconocido: ${a}`)
    const nombre = a.slice(2)
    if (nombre === 'reemplazar') o[nombre] = true
    else if (nombre === 'tecnico' || nombre === 'horas') {
      if (args[i + 1] === undefined || args[i + 1].startsWith('--')) throw new Error(`Falta el valor de --${nombre}.`)
      o[nombre] = args[++i]
    } else throw new Error(`Opción no reconocida: --${nombre}`)
  }
  return o
}

async function iniciar () {
  const cfg = leerConfig()
  if (fs.existsSync(`${cfg.dir}/boveda.json`)) throw new Error('Ya hay un grupo iniciado en esta carpeta.')
  const frase = await obtenerFrase(cfg, { confirmar: !process.env.CAMPO_FRASE })
  console.log('Creando la bóveda (puede tardar unos segundos)...')
  const grupo = await iniciarGrupo(cfg.dir, frase)
  console.log(`Grupo creado. Identificador público: ${grupo}`)
}

async function invitar (args) {
  const o = opciones(args)
  const cfg = leerConfig()
  if (!fs.existsSync(`${cfg.dir}/boveda.json`)) throw new Error('No hay grupo: ejecute primero «iniciar».')
  const frase = await obtenerFrase(cfg)
  const { bootstrap } = abrirBoveda(cfg.dir, frase)
  const horas = o.horas === undefined ? 24 : Number(o.horas)
  const r = crearInvitacionTecnico(cfg.dir, bootstrap, { usuario: o.tecnico, horas, reemplazar: !!o.reemplazar })
  if (r.reemplazadas) console.error(`Se anuló la invitación anterior sin usar de «${o.tecnico}».`)
  console.error(`Invitación para «${o.tecnico}» (vence ${new Date(r.expira).toISOString()}; un solo uso; el nodo debe estar en «servir»):`)
  console.log(r.invitacion)
}

async function servir () {
  const cfg = leerConfig(process.env, { requerirApi: true })
  const previo = leerEstado(cfg.dir)
  if (previo && previo.enEjecucion && previo.pid !== process.pid && procesoVivo(previo.pid)) {
    throw new Error(`Ya hay un nodo en ejecución en esta carpeta (pid ${previo.pid}).`)
  }
  await obtenerFrase(cfg)
  const log = crearLog(() => [cfg.token, cfg.frase])
  const nodo = await crearNodo(cfg, { log })
  await nodo.iniciar()
  let cerrando = false
  const apagar = async (senal) => {
    if (cerrando) return
    cerrando = true
    log.info(`Recibida ${senal}: cerrando de forma ordenada...`)
    try { await nodo.cerrar() } catch (e) { log.error('Error al cerrar: ' + e.message) }
    process.exit(0)
  }
  process.on('SIGINT', () => apagar('SIGINT'))
  process.on('SIGTERM', () => apagar('SIGTERM'))
}

function estado () {
  const cfg = leerConfig()
  const e = leerEstado(cfg.dir)
  if (!e) throw new Error('Sin datos de estado: ejecute «servir» al menos una vez.')
  const vivo = e.enEjecucion && procesoVivo(e.pid)
  console.log(vivo ? `Nodo en ejecución (pid ${e.pid}).` : 'El nodo no está en ejecución; se muestran los datos de la última ejecución.')
  console.log(`Actualizado: ${e.actualizado}`)
  console.log(`Visitas en la vista: ${e.visitasEnVista}`)
  console.log(`Ingeridas en la API: ${e.ingeridas}`)
  console.log(`Pendientes: ${e.pendientes}`)
  console.log(`Rechazadas: ${e.rechazadas}`)
  if (e.ingestaDetenida) console.log(`Ingesta DETENIDA: ${e.ingestaMotivo}`)
  console.log(`Llave de la unidad (Hyperdrive): ${e.llaveUnidad}`)
  const inv = cargarInvitaciones(cfg.dir)
  const ahora = Date.now()
  for (const i of inv) {
    const s = i.usada ? 'usada' : i.revocada ? 'anulada' : vigente(i, ahora) ? 'vigente' : 'vencida'
    console.log(`Invitación ${i.id.slice(0, 8)} técnico «${i.usuario}»: ${s}`)
  }
}

async function principal () {
  const [comando, ...args] = process.argv.slice(2)
  switch (comando) {
    case 'iniciar': return iniciar()
    case 'invitar': return invitar(args)
    case 'servir': return servir()
    case 'estado': return estado()
    default: console.log(AYUDA); if (comando && comando !== 'ayuda' && comando !== '--ayuda') process.exitCode = 1
  }
}

principal().then(() => { if (process.argv[2] !== 'servir') process.exit(process.exitCode || 0) }).catch((e) => {
  console.error('Error: ' + e.message)
  process.exit(1)
})
