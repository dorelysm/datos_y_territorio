'use strict'
const test = require('brittle')
const path = require('path')
const fs = require('fs')
const { huellaFoto } = require('nucleo-campo')
const { Ingesta, ErrorConfiguracion } = require('../ingesta')
const { leerConfig } = require('../config')
const { crearLog } = require('../log')
const { TOKEN, FOTO, visita, esperar, registroLocal, apiFalsa, capturarConsola, logMemoria } = require('./ayudas')

async function preparar (t, extra = {}) {
  const api = await apiFalsa(t)
  const registro = extra.registro || await registroLocal(t)
  const dir = await t.tmp()
  const log = logMemoria()
  const crear = (o = {}) => new Ingesta({
    registro, urlApi: api.url, token: TOKEN, archivo: path.join(dir, 'ingesta.json'), log,
    backoffBaseMs: 5, backoffTopeMs: 40, intervaloMs: 50, ...extra, ...o
  })
  return { api, registro, dir, log, crear }
}

test('mapea los campos al esquema de la API y envía por lotes', async (t) => {
  const { api, registro, crear } = await preparar(t)
  const vs = [visita({ foto: FOTO }), visita({ observaciones: undefined }), visita(), visita(), visita()]
  for (const v of vs) await registro.agregarVisita(v)
  const ing = crear({ tamLote: 2 })
  const est = await ing.ciclo()

  t.is(api.solicitudes.length, 3, '5 versiones en lotes de 2 = 3 peticiones')
  t.alike(api.solicitudes.map((s) => s.cuerpo.visitas.length), [2, 2, 1])
  t.is(api.solicitudes[0].cabeceras['x-campo-token'], TOKEN, 'token en la cabecera')
  const enviadas = api.solicitudes.flatMap((s) => s.cuerpo.visitas)
  const conFoto = enviadas.find((v) => v.id_visita === vs[0].id_visita)
  t.alike(conFoto, {
    id_visita: vs[0].id_visita, version: 1, id_inmueble: 'INM-00001', tecnico: 'tecnico1', fecha_hora: '2026-12-01T10:00:00Z',
    latitud: 4.65, longitud: -74.1, material_predominante: 'madera', estado_estructural: 'regular',
    tipo_ocupacion: 'vivienda', estado_seguimiento: 'visitado', observaciones: 'Grietas en el muro norte.',
    tiene_foto: true, foto_sha256: huellaFoto(FOTO)
  }, 'campos exactos; foto -> tiene_foto + foto_sha256')
  t.absent('foto' in conFoto, 'nunca se envía la foto')
  t.absent(JSON.stringify(api.solicitudes).includes(FOTO), 'ni los bytes de la foto')
  const sinObs = enviadas.find((v) => v.id_visita === vs[1].id_visita)
  t.absent('observaciones' in sinObs, 'sin observaciones no se envía el campo')
  t.is(sinObs.tiene_foto, false)
  t.absent('foto_sha256' in sinObs)
  t.is(est.ingeridas, 5)
  t.is(est.pendientes, 0)
})

test('reenvío idempotente: duplicadas cuentan como hechas', async (t) => {
  const { api, registro, dir, crear } = await preparar(t)
  const v = visita()
  await registro.agregarVisita(v)
  await crear().ciclo()
  fs.rmSync(path.join(dir, 'ingesta.json')) // se pierde el cursor: se reenvía todo
  const ing2 = crear()
  const est = await ing2.ciclo()
  t.is(api.solicitudes.length, 2, 'se reenvió')
  t.is(est.ingeridas, 1, 'la duplicada se da por hecha')
  t.is(est.pendientes, 0)
  await ing2.ciclo()
  t.is(api.solicitudes.length, 2, 'ya no se vuelve a enviar')
})

test('reintenta tras 503 y tras un corte de red, y luego tiene éxito', async (t) => {
  const { api, registro, log, crear } = await preparar(t)
  await registro.agregarVisita(visita())
  api.guion.push(503, 'cortar', 502)
  const est = await crear().ciclo()
  t.is(api.solicitudes.length, 4, '3 fallos + 1 éxito')
  t.is(est.ingeridas, 1)
  t.is(log.lineas.filter((l) => l.includes('se reintenta')).length, 3, 'se avisó de cada reintento')
})

test('el retroceso es exponencial, con jitter y con tope', async (t) => {
  const { crear } = await preparar(t)
  const ing = crear({ backoffBaseMs: 1000, backoffTopeMs: 300000, aleatorio: () => 1 })
  t.is(ing._espera(0), 1000)
  t.is(ing._espera(3), 8000)
  t.is(ing._espera(30), 300000, 'tope de 5 minutos')
  const bajo = crear({ backoffBaseMs: 1000, backoffTopeMs: 300000, aleatorio: () => 0 })
  t.is(bajo._espera(3), 4000, 'jitter mínimo = 50 %')
})

test('401 detiene la ingesta con un mensaje claro y sin filtrar el token', async (t) => {
  const { api, registro } = await preparar(t)
  await registro.agregarVisita(visita())
  const dir = await t.tmp()
  const log = crearLog(() => ['otro-token-incorrecto'])
  const ing = new Ingesta({ registro, urlApi: api.url, token: 'otro-token-incorrecto', archivo: path.join(dir, 'i.json'), log, intervaloMs: 20 })
  const lineas = await capturarConsola(async () => {
    ing.iniciar()
    t.ok(await esperar(() => ing.detenida, 10000), 'la ingesta se detuvo')
    await ing.detener()
  })
  t.is(api.solicitudes.length, 1, 'no se reintenta')
  t.ok(ing.motivoDetencion.includes('CAMPO_INGEST_TOKEN'))
  t.ok(lineas.some((l) => l.includes('Ingesta detenida') && l.includes('401')))
  t.absent(lineas.join('\n').includes('otro-token-incorrecto'), 'el token no aparece en los logs')
  t.is(ing.estadisticas().ingeridas, 0)
})

test('ciclo lanza ErrorConfiguracion ante 401 y ante otros 4xx', async (t) => {
  const { api, registro, crear } = await preparar(t)
  await registro.agregarVisita(visita())
  api.guion.push(401)
  await t.exception(crear().ciclo(), ErrorConfiguracion)
  api.guion.push(404)
  await t.exception(crear().ciclo(), /404/)
})

test('las rechazadas se guardan con su motivo y no se reintentan', async (t) => {
  const { api, registro, dir, log, crear } = await preparar(t)
  const mala = visita({ observaciones: 'contenido sensible de la visita' })
  const buena = visita()
  await registro.agregarVisita(mala)
  await registro.agregarVisita(buena)
  api.rechazar.add(mala.id_visita)
  const est = await crear().ciclo()
  t.is(est.rechazadas, 1)
  t.is(est.ingeridas, 1)
  const cursor = JSON.parse(fs.readFileSync(path.join(dir, 'ingesta.json'), 'utf-8'))
  t.is(cursor.rechazadas[`${mala.id_visita}/1`], 'id_inmueble: inmueble desconocido.')
  t.ok(log.lineas.some((l) => l.includes(mala.id_visita)), 'se registra el id')
  t.absent(log.lineas.join('\n').includes('contenido sensible'), 'no se registra el contenido')
  const antes = api.solicitudes.length
  await crear().ciclo()
  t.is(api.solicitudes.length, antes, 'no se reenvía')
})

test('el cursor sobrevive al reinicio: no reenvía lo confirmado y envía lo nuevo', async (t) => {
  const { api, registro, crear } = await preparar(t)
  const a = visita(); const b = visita()
  await registro.agregarVisita(a)
  await registro.agregarVisita(b)
  await crear().ciclo()
  t.is(api.solicitudes.length, 1)
  const c = visita()
  await registro.agregarVisita(c)
  const reiniciada = crear() // instancia nueva, lee el archivo
  t.is(reiniciada.estadisticas().ingeridas, 2)
  await reiniciada.ciclo()
  t.is(api.solicitudes.length, 2)
  t.alike(api.solicitudes[1].cuerpo.visitas.map((v) => v.id_visita), [c.id_visita], 'solo la nueva')
})

test('una versión nueva de una visita ya ingerida se envía en orden', async (t) => {
  const { api, registro, crear } = await preparar(t)
  const v = visita()
  await registro.agregarVisita(v)
  await crear().ciclo()
  await registro.editarVisita({ ...v, estado_seguimiento: 'resuelto' })
  await crear().ciclo()
  const ultimo = api.solicitudes[api.solicitudes.length - 1].cuerpo.visitas
  t.alike(ultimo.map((x) => [x.version, x.estado_seguimiento]), [[2, 'resuelto']])
})

test('configuración: https obligatorio salvo 127.0.0.1/localhost; token y frase no salen al imprimir', async (t) => {
  await t.exception(() => leerConfig({ CAMPO_URL_API: 'http://api.ejemplo.org' }), /https/)
  t.is(leerConfig({ CAMPO_URL_API: 'http://127.0.0.1:8200/' }).urlApi, 'http://127.0.0.1:8200')
  t.is(leerConfig({ CAMPO_URL_API: 'http://localhost:8200' }).urlApi, 'http://localhost:8200')
  t.is(leerConfig({ CAMPO_URL_API: 'https://api.ejemplo.org/' }).urlApi, 'https://api.ejemplo.org')
  await t.exception(() => leerConfig({}, { requerirApi: true }), /CAMPO_URL_API/)
  await t.exception(() => leerConfig({ CAMPO_URL_API: 'https://a.org' }, { requerirApi: true }), /CAMPO_INGEST_TOKEN/)
  const c = leerConfig({ CAMPO_URL_API: 'https://a.org', CAMPO_INGEST_TOKEN: 'secreto-1234', CAMPO_FRASE: 'frase-secreta' }, { requerirApi: true })
  t.is(c.token, 'secreto-1234')
  const txt = JSON.stringify(c) + require('util').inspect(c)
  t.absent(txt.includes('secreto-1234') || txt.includes('frase-secreta'))
})
