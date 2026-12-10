'use strict'
const test = require('brittle')
const fs = require('fs')
const os = require('os')
const path = require('path')
const { Servicio } = require('../lib/servicio')

const RAPIDO = { opslimit: 2, memlimit: 8 * 1024 * 1024 } // solo pruebas (Argon2id liviano)
const FRASE = 'una frase de paso bien larga'
const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'campo-servicio-'))
const LISTA = {
  tecnico: 'tecnico1',
  inmuebles: [{ id_inmueble: 'INM-SECRETO-777', direccion_aprox: 'Calle Reservada 12' }],
  listas: { material_predominante: ['concreto'], estado_estructural: ['bueno'], tipo_ocupacion: ['vivienda'], estado_seguimiento: ['visitado'] }
}

function recorrer (dir, acc = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const r = path.join(dir, e.name)
    if (e.isDirectory()) recorrer(r, acc); else acc.push(r)
  }
  return acc
}

test('crear bóveda: frase corta o distinta se rechaza; nunca se guarda la frase', async (t) => {
  const dir = tmp()
  const s = new Servicio({ dir, opcionesBoveda: RAPIDO })
  t.absent(s.hayBoveda)
  await t.exception(s.crearBoveda('corta', 'corta'), /al menos 12/)
  await t.exception(s.crearBoveda(FRASE, FRASE + 'x'), /no coinciden/)
  const e = await s.crearBoveda(FRASE, FRASE)
  t.ok(e.hayBoveda && e.abierto && !e.emparejado)
  for (const f of recorrer(dir)) t.absent(fs.readFileSync(f).includes(FRASE), 'la frase no está en ' + path.basename(f))
  await t.exception(s.crearBoveda(FRASE, FRASE), /Ya existe/)
  await s.cerrar()
})

test('abrir: frase incorrecta da un mensaje claro; la lista guardada solo se lee con la frase', async (t) => {
  const dir = tmp()
  const a = new Servicio({ dir, opcionesBoveda: RAPIDO })
  await a.crearBoveda(FRASE, FRASE)
  a.guardarListaDescargada(LISTA)
  t.is(a.ajustes().tecnico, 'tecnico1', 'el técnico del login queda como nombre por defecto')
  await a.cerrar()

  for (const f of recorrer(dir)) {
    const c = fs.readFileSync(f)
    t.absent(c.includes('INM-SECRETO-777') || c.includes('Calle Reservada'), 'sin texto en claro en ' + path.basename(f))
  }

  const b = new Servicio({ dir, opcionesBoveda: RAPIDO })
  await t.exception(b.abrirBoveda('frase incorrecta de largo suficiente'), /Frase de paso incorrecta/)
  t.absent(b.abierto)
  t.is(b.leerLista(), null, 'cerrada: no entrega la lista')
  await b.abrirBoveda(FRASE)
  t.is(b.leerLista().inmuebles[0].id_inmueble, 'INM-SECRETO-777')
  t.absent(b.emparejado, 'sin invitación no hay registro')
  await t.exception(b.visitas(), /no está emparejado/)
  await b.cerrar()
})

test('ajustes: URL y técnico', async (t) => {
  const s = new Servicio({ dir: tmp(), version: '9.9.9' })
  t.alike(s.ajustes(), {})
  s.guardarAjustes({ urlApi: ' http://127.0.0.1:9000 ', tecnico: ' Ana ' })
  t.is(s.estado().ajustes.urlApi, 'http://127.0.0.1:9000')
  t.is(s.estado().ajustes.tecnico, 'Ana')
  t.is(s.estado().version, '9.9.9')
})
