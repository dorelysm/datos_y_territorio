'use strict'
const test = require('brittle')
const http = require('http')
const { descargarLista, normalizarUrl } = require('../lib/api')

const LISTA = {
  inmuebles: [{ id_inmueble: 'INM-1', direccion_aprox: 'Calle 1', nivel_amenaza: 'alta' }],
  listas: { material_predominante: ['concreto'], estado_estructural: ['bueno'], tipo_ocupacion: ['vivienda'], estado_seguimiento: ['visitado'] }
}

// API falsa con la misma mecánica que api/rutas/auth.py: cookie de sesión + CSRF en las escrituras.
function servidor (opciones = {}) {
  const registro = { llamadas: [], cerrada: false }
  const srv = http.createServer((req, res) => {
    let cuerpo = ''
    req.on('data', (c) => { cuerpo += c })
    req.on('end', () => {
      registro.llamadas.push(`${req.method} ${req.url}`)
      const json = (codigo, obj, cab = {}) => {
        res.writeHead(codigo, { 'Content-Type': 'application/json', ...cab })
        res.end(JSON.stringify(obj))
      }
      const conSesion = (req.headers.cookie || '').includes('sesion=abc123')
      if (req.method === 'POST' && req.url === '/api/auth/login') {
        const d = JSON.parse(cuerpo)
        registro.cuerpoLogin = d
        if (opciones.limite) return json(429, { detail: 'Demasiados intentos fallidos.' })
        if (d.username !== 'tecnico1' || d.password !== 'clave-correcta') return json(401, { detail: 'Usuario o clave incorrectos.' })
        return json(200, { usuario: { username: 'tecnico1', rol: opciones.rol || 'tecnico' }, csrf_token: 'csrf-xyz' },
          { 'Set-Cookie': 'sesion=abc123; HttpOnly; Path=/; SameSite=lax' })
      }
      if (req.method === 'GET' && req.url === '/api/campo/mi-lista') {
        if (!conSesion) return json(401, { detail: 'No autenticado.' })
        if (opciones.rol === 'ciudadano') return json(403, { detail: 'Rol no autorizado.' })
        return json(200, opciones.rara ? { otra: 1 } : LISTA)
      }
      if (req.method === 'POST' && req.url === '/api/auth/logout') {
        if (!conSesion) return json(401, { detail: 'No autenticado.' })
        if (req.headers['x-csrf-token'] !== 'csrf-xyz') return json(403, { detail: 'Token CSRF ausente o incorrecto.' })
        registro.cerrada = true
        return json(200, { detalle: 'Sesión cerrada.' })
      }
      json(404, { detail: 'no' })
    })
  })
  return new Promise((resolve) => srv.listen(0, '127.0.0.1', () => resolve({ srv, registro, url: `http://127.0.0.1:${srv.address().port}` })))
}

test('descarga la lista: login, mi-lista y logout con CSRF', async (t) => {
  const { srv, registro, url } = await servidor()
  t.teardown(() => srv.close())
  const r = await descargarLista({ urlApi: url, usuario: 'tecnico1', clave: 'clave-correcta' })
  t.alike(r.inmuebles, LISTA.inmuebles)
  t.alike(r.listas, LISTA.listas)
  t.is(r.tecnico, 'tecnico1')
  t.alike(registro.llamadas, ['POST /api/auth/login', 'GET /api/campo/mi-lista', 'POST /api/auth/logout'])
  t.ok(registro.cerrada, 'el logout llevó cookie y X-CSRF-Token válidos')
})

test('clave incorrecta: mensaje en español y sin pedir la lista', async (t) => {
  const { srv, registro, url } = await servidor()
  t.teardown(() => srv.close())
  await t.exception(descargarLista({ urlApi: url, usuario: 'tecnico1', clave: 'mala' }), /Usuario o clave incorrectos/)
  t.alike(registro.llamadas, ['POST /api/auth/login'])
})

test('bloqueo por intentos (429), rol sin permiso (403) y respuesta rara', async (t) => {
  const a = await servidor({ limite: true })
  t.teardown(() => a.srv.close())
  await t.exception(descargarLista({ urlApi: a.url, usuario: 'x', clave: 'y' }), /Demasiados intentos/)
  const b = await servidor({ rol: 'ciudadano' })
  t.teardown(() => b.srv.close())
  await t.exception(descargarLista({ urlApi: b.url, usuario: 'tecnico1', clave: 'clave-correcta' }), /Rol no autorizado/)
  t.ok(b.registro.cerrada, 'cierra la sesión aunque falle la lista')
  const c = await servidor({ rara: true })
  t.teardown(() => c.srv.close())
  await t.exception(descargarLista({ urlApi: c.url, usuario: 'tecnico1', clave: 'clave-correcta' }), /formato esperado/)
})

test('API apagada, URL inválida y datos vacíos', async (t) => {
  await t.exception(descargarLista({ urlApi: 'http://127.0.0.1:1', usuario: 'a', clave: 'b', tiempoMs: 3000 }), /No se pudo conectar/)
  await t.exception(descargarLista({ urlApi: 'ftp://x', usuario: 'a', clave: 'b' }), /http/)
  await t.exception(descargarLista({ urlApi: 'no es url', usuario: 'a', clave: 'b' }), /no es válida/)
  await t.exception(descargarLista({ urlApi: 'http://127.0.0.1:8000', usuario: '', clave: '' }), /usuario y tu clave/)
  t.is(normalizarUrl('http://127.0.0.1:8000/algo/'), 'http://127.0.0.1:8000')
})
