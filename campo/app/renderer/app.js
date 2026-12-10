import { reducirArchivo } from './foto.mjs'

const bridge = window.bridge
const decoder = new TextDecoder('utf-8')
const PRINCIPAL = '/workers/main.js'
const URL_POR_DEFECTO = 'http://127.0.0.1:8000'
const $ = (id) => document.getElementById(id)

// ---- Conexión con el worker (JSON por la tubería, prefijo "rpc " / "evt ") ----
let siguienteId = 1
const pendientesRpc = new Map()
let workerListo
const esperarWorker = new Promise((r) => (workerListo = r))

function rpc(op, args = {}) {
  return new Promise((resolve, reject) => {
    const id = siguienteId++
    pendientesRpc.set(id, { resolve, reject })
    bridge.writeWorkerIPC(PRINCIPAL, 'rpc ' + JSON.stringify({ id, op, args }))
  })
}

bridge.onWorkerIPC(PRINCIPAL, (data) => {
  const texto = decoder.decode(data)
  if (texto === 'worker-listo') return workerListo()
  if (texto.startsWith('rpc ')) {
    const m = JSON.parse(texto.slice(4))
    const p = pendientesRpc.get(m.id)
    if (!p) return
    pendientesRpc.delete(m.id)
    return m.ok ? p.resolve(m.resultado) : p.reject(new Error(m.error))
  }
  if (texto.startsWith('evt ')) {
    const e = JSON.parse(texto.slice(4))
    if (e.evento === 'pares') mostrarPares(e.pares)
    return
  }
  if (texto === 'updating') avisar('Descargando una versión nueva de la app…')
  if (texto === 'updated') mostrarActualizacion()
})
bridge.onWorkerStderr(PRINCIPAL, (d) => console.error('worker stderr:', decoder.decode(d)))
bridge.onWorkerStdout(PRINCIPAL, (d) => console.log('worker stdout:', decoder.decode(d)))
bridge.onWorkerExit(PRINCIPAL, (code) => {
  avisar('El proceso interno se detuvo (código ' + code + '). Cierra y vuelve a abrir la app.', true)
})

// ---- Utilidades de interfaz ----
let estado = null
let lista = null // {tecnico, inmuebles, listas, descargada}
let visitas = [] // visitas actuales (sin foto)
let vistaActual = null

function avisar(texto, malo = false) {
  const m = $('mensaje')
  m.textContent = texto
  m.classList.toggle('malo', malo)
  m.hidden = !texto
}

function mostrarVista(nombre, enfocar = true) {
  vistaActual = nombre
  for (const s of document.querySelectorAll('.vista')) s.hidden = s.id !== 'v-' + nombre
  for (const b of $('nav').querySelectorAll('button')) {
    if (b.dataset.vista === nombre) b.setAttribute('aria-current', 'page')
    else b.removeAttribute('aria-current')
  }
  if (enfocar) $('principal').focus()
}

function mostrarPares(n) {
  const c = $('conexion')
  c.textContent = n > 0 ? `Conectado con ${n} ${n === 1 ? 'equipo' : 'equipos'}` : 'Sin conexión con otros equipos'
  c.classList.toggle('ok', n > 0)
}

function mostrarPendientes(n) {
  const p = $('pendientes')
  p.hidden = n === 0
  p.textContent = n === 1 ? '1 visita pendiente de sincronizar' : `${n} visitas pendientes de sincronizar`
}

function mostrarActualizacion() {
  if ($('b-actualizar-app')) return
  const b = document.createElement('button')
  b.id = 'b-actualizar-app'
  b.type = 'button'
  b.textContent = 'Instalar la versión nueva y reiniciar'
  b.onclick = async () => {
    b.disabled = true
    try {
      await bridge.applyUpdate()
      await bridge.appAfterUpdate()
    } catch (err) {
      avisar('No se pudo actualizar: ' + err.message, true)
    }
  }
  $('mensaje').after(b)
  avisar('Hay una versión nueva de la app.')
}

function limpiarErrores(raiz) {
  for (const p of raiz.querySelectorAll('.error')) p.textContent = ''
  for (const el of raiz.querySelectorAll('[aria-invalid]')) el.removeAttribute('aria-invalid')
}

function conBoton(boton, textoOcupado, fn) {
  return async (...a) => {
    const original = boton.textContent
    boton.disabled = true
    boton.textContent = textoOcupado
    try {
      return await fn(...a)
    } finally {
      boton.disabled = false
      boton.textContent = original
    }
  }
}

const fecha = (iso) => (iso ? new Date(iso).toLocaleString('es-CO') : '')

// ---- Arranque y enrutado ----
async function refrescarEstado() {
  estado = await rpc('estado')
  return estado
}

async function enrutar() {
  await refrescarEstado()
  $('nav').hidden = !estado.abierto
  $('aj-version').textContent = estado.version || bridge.pkg().version
  if (!estado.hayBoveda) return mostrarVista('crear')
  if (!estado.abierto) return mostrarVista('desbloquear')
  lista = await rpc('leerLista')
  mostrarPares(estado.pares)
  if (!estado.emparejado) return abrirEmparejar()
  await abrirLista()
}

// ---- Desbloqueo ----
$('crear-ver').onchange = (e) => {
  $('crear-frase').type = $('crear-conf').type = e.target.checked ? 'text' : 'password'
}
$('desb-ver').onchange = (e) => {
  $('desb-frase').type = e.target.checked ? 'text' : 'password'
}

$('f-crear').onsubmit = async (e) => {
  e.preventDefault()
  limpiarErrores($('f-crear'))
  const frase = $('crear-frase').value
  const conf = $('crear-conf').value
  if (frase.length < 12) {
    $('err-crear-frase').textContent = 'La frase debe tener al menos 12 caracteres.'
    $('crear-frase').setAttribute('aria-invalid', 'true')
    return $('crear-frase').focus()
  }
  if (frase !== conf) {
    $('err-crear-conf').textContent = 'Las dos frases no coinciden.'
    $('crear-conf').setAttribute('aria-invalid', 'true')
    return $('crear-conf').focus()
  }
  const boton = e.submitter
  try {
    await conBoton(boton, 'Creando… (unos segundos)', () => rpc('crearBoveda', { frase, confirmacion: conf }))()
    $('crear-frase').value = $('crear-conf').value = ''
    avisar('Bóveda creada. Ahora empareja este equipo.')
    await enrutar()
  } catch (err) {
    $('err-crear-frase').textContent = err.message
  }
}

$('f-desbloquear').onsubmit = async (e) => {
  e.preventDefault()
  limpiarErrores($('f-desbloquear'))
  const frase = $('desb-frase').value
  if (!frase) {
    $('err-desb-frase').textContent = 'Escribe tu frase de paso.'
    return $('desb-frase').focus()
  }
  try {
    await conBoton(e.submitter, 'Desbloqueando… (unos segundos)', () => rpc('abrirBoveda', { frase }))()
    $('desb-frase').value = ''
    avisar('')
    await enrutar()
  } catch (err) {
    $('err-desb-frase').textContent = err.message
    $('desb-frase').setAttribute('aria-invalid', 'true')
    $('desb-frase').select()
  }
}

// ---- Emparejamiento ----
function abrirEmparejar() {
  $('emp-estado').textContent = estado.emparejado
    ? `Emparejado. Grupo ${estado.grupo}.`
    : 'Este equipo todavía no está emparejado. Pega la invitación para unirte al grupo.'
  $('f-emparejar').hidden = estado.emparejado
  mostrarVista('emparejar')
}

$('f-emparejar').onsubmit = async (e) => {
  e.preventDefault()
  limpiarErrores($('f-emparejar'))
  const invitacion = $('emp-invitacion').value.trim()
  if (!invitacion) {
    $('err-emp').textContent = 'Pega la invitación.'
    return $('emp-invitacion').focus()
  }
  try {
    await conBoton(e.submitter, 'Emparejando… (hasta 30 s)', () => rpc('emparejar', { invitacion }))()
    $('emp-invitacion').value = ''
    await refrescarEstado()
    avisar(`Emparejado. Grupo ${estado.grupo}.`)
    abrirEmparejar()
  } catch (err) {
    $('err-emp').textContent = err.message
  }
}

// ---- Lista de visitas ----
const INSIGNIAS = [
  [(i) => i.construccion_nueva && i.sin_visita, 'Construcción nueva sin visita'],
  [(i) => i.dato_imputado, 'Dato imputado'],
  [(i) => String(i.nivel_amenaza || '').toLowerCase() === 'alta', 'Amenaza alta']
]

async function cargarVisitas() {
  try {
    const r = await rpc('visitas')
    visitas = r.visitas
    mostrarPendientes(r.pendientes)
  } catch {
    visitas = [] // sin emparejar todavía
    mostrarPendientes(0)
  }
}

function crearInsignia(texto, clase = '') {
  const s = document.createElement('span')
  s.className = 'insignia ' + clase
  s.textContent = texto
  return s
}

function dibujarLista() {
  const ol = $('lista')
  ol.replaceChildren()
  $('lista-info').textContent = lista
    ? `Descargada el ${fecha(lista.descargada)}. ${lista.inmuebles.length} inmuebles.`
    : 'Todavía no hay lista. Pulsa «Actualizar lista» con conexión a la API.'
  if (!lista) return
  for (const inm of lista.inmuebles) {
    const li = document.createElement('li')
    const h = document.createElement('h3')
    h.textContent = `${inm.id_inmueble} — ${inm.direccion_aprox || 'sin dirección'}`
    li.append(h)
    const det = document.createElement('p')
    det.className = 'nota'
    det.textContent = [inm.barrio, inm.id_zona && 'zona ' + inm.id_zona, inm.tipo_amenaza].filter(Boolean).join(' · ')
    li.append(det)
    const ins = document.createElement('div')
    ins.className = 'insignias'
    for (const [prueba, texto] of INSIGNIAS) if (prueba(inm)) ins.append(crearInsignia(texto))
    if (ins.children.length) li.append(ins)
    const propias = visitas
      .filter((v) => v.id_inmueble === inm.id_inmueble)
      .sort((a, b) => (a.fecha_hora < b.fecha_hora ? 1 : -1))
    for (const v of propias) {
      const d = document.createElement('div')
      d.className = 'visita-previa'
      const t = document.createElement('span')
      t.textContent = `Visita del ${fecha(v.fecha_hora)} (versión ${v.version}, ${v.estado_seguimiento}) `
      d.append(t)
      if (v.pendiente) d.append(crearInsignia('Pendiente de sincronizar', 'aviso'))
      const b = document.createElement('button')
      b.type = 'button'
      b.textContent = 'Editar'
      b.setAttribute('aria-label', `Editar la visita de ${inm.id_inmueble}`)
      b.onclick = () => abrirFormulario(inm, v.id_visita)
      d.append(' ', b)
      li.append(d)
    }
    const nueva = document.createElement('button')
    nueva.type = 'button'
    nueva.className = 'primario'
    nueva.textContent = 'Registrar visita'
    nueva.setAttribute('aria-label', `Registrar visita en ${inm.id_inmueble}`)
    nueva.onclick = () => abrirFormulario(inm, null)
    li.append(nueva)
    ol.append(li)
  }
}

async function abrirLista() {
  lista = await rpc('leerLista')
  await cargarVisitas()
  dibujarLista()
  mostrarVista('lista')
}

$('b-actualizar').onclick = () => {
  $('api-url').textContent = estado.ajustes.urlApi || URL_POR_DEFECTO
  $('err-api').textContent = ''
  $('f-api').hidden = false
  $('api-usuario').focus()
}
$('api-cancelar').onclick = () => {
  $('f-api').hidden = true
  $('api-clave').value = ''
  $('b-actualizar').focus()
}
$('f-api').onsubmit = async (e) => {
  e.preventDefault()
  $('err-api').textContent = ''
  const usuario = $('api-usuario').value.trim()
  const clave = $('api-clave').value
  if (!usuario || !clave) {
    $('err-api').textContent = 'Escribe tu usuario y tu clave.'
    return
  }
  try {
    await conBoton(e.submitter, 'Descargando…', async () => {
      const r = await bridge.descargarLista({ urlApi: estado.ajustes.urlApi || URL_POR_DEFECTO, usuario, clave })
      if (!r.ok) throw new Error(r.error)
      await rpc('guardarLista', { lista: r.lista })
    })()
    $('api-clave').value = ''
    $('api-usuario').value = ''
    $('f-api').hidden = true
    await refrescarEstado()
    avisar('Lista actualizada y guardada cifrada en este equipo.')
    await abrirLista()
  } catch (err) {
    $('api-clave').value = ''
    $('err-api').textContent = err.message
  }
}

// ---- Formulario de visita ----
let inmuebleActual = null
let visitaActual = null // visita completa si se edita
let fotoNueva = null // base64 si se eligió una foto
let quitarFoto = false

function llenarSelect(select, valores, seleccionado) {
  select.replaceChildren()
  const vacio = document.createElement('option')
  vacio.value = ''
  vacio.textContent = 'Selecciona…'
  select.append(vacio)
  const lista = [...valores]
  if (seleccionado && !lista.includes(seleccionado)) lista.push(seleccionado)
  for (const v of lista) {
    const o = document.createElement('option')
    o.value = o.textContent = v
    select.append(o)
  }
  select.value = seleccionado || ''
}

function mostrarFoto(base64) {
  const img = $('foto-vista')
  img.hidden = !base64
  $('b-quitar-foto').hidden = !base64
  if (base64) img.src = 'data:image/jpeg;base64,' + base64
  else img.removeAttribute('src')
}

async function abrirFormulario(inm, idVisita) {
  if (!lista) return avisar('Descarga primero la lista para tener las listas cerradas.', true)
  if (!estado.ajustes.tecnico) {
    avisar('Escribe el nombre del técnico en Ajustes antes de registrar visitas.', true)
    return abrirAjustes()
  }
  inmuebleActual = inm
  visitaActual = idVisita ? await rpc('visita', { id: idVisita }) : null
  fotoNueva = null
  quitarFoto = false
  limpiarErrores($('f-visita'))
  $('resumen-errores').hidden = true
  $('visita-inmueble').textContent = `Inmueble ${inm.id_inmueble} — ${inm.direccion_aprox || 'sin dirección'}`
  $('t-visita').textContent = visitaActual ? `Editar visita (versión ${visitaActual.version} → ${visitaActual.version + 1})` : 'Nueva visita'
  const base = visitaActual || inm
  llenarSelect($('v-material'), lista.listas.material_predominante, base.material_predominante)
  llenarSelect($('v-estado'), lista.listas.estado_estructural, base.estado_estructural)
  llenarSelect($('v-ocupacion'), lista.listas.tipo_ocupacion, base.tipo_ocupacion)
  llenarSelect($('v-seguimiento'), lista.listas.estado_seguimiento, visitaActual ? visitaActual.estado_seguimiento : 'visitado')
  $('v-lat').value = base.latitud ?? ''
  $('v-lon').value = base.longitud ?? ''
  $('v-obs').value = visitaActual ? visitaActual.observaciones || '' : ''
  $('v-foto').value = ''
  mostrarFoto(visitaActual ? visitaActual.foto : null)
  $('gps-info').textContent = ''
  actualizarCuenta()
  await dibujarHistorial()
  mostrarVista('visita')
  $('v-material').focus()
}

async function dibujarHistorial() {
  const ol = $('historial-lista')
  ol.replaceChildren()
  $('historial').hidden = !visitaActual
  if (!visitaActual) return
  const versiones = await rpc('versiones', { id: visitaActual.id_visita })
  for (const v of versiones.slice().reverse()) {
    const li = document.createElement('li')
    li.textContent = `Versión ${v.version}, ${fecha(v.fecha_hora)}, ${v.tecnico}: ${v.estado_seguimiento}, ${v.material_predominante}, ${v.estado_estructural}, ${v.tipo_ocupacion}${v.observaciones ? '. ' + v.observaciones : ''}`
    ol.append(li)
  }
}

function actualizarCuenta() {
  $('obs-cuenta').textContent = `${$('v-obs').value.length} de 1000 caracteres`
}
$('v-obs').oninput = actualizarCuenta

$('b-gps').onclick = () => {
  const info = $('gps-info')
  if (!('geolocation' in navigator)) {
    info.textContent = 'Este equipo no ofrece GPS. Escribe la latitud y la longitud a mano.'
    return $('v-lat').focus()
  }
  info.textContent = 'Buscando ubicación…'
  navigator.geolocation.getCurrentPosition(
    (p) => {
      $('v-lat').value = p.coords.latitude.toFixed(6)
      $('v-lon').value = p.coords.longitude.toFixed(6)
      info.textContent = 'Ubicación tomada. Revísala antes de guardar.'
    },
    () => {
      info.textContent = 'No se pudo obtener la ubicación. Escribe la latitud y la longitud a mano.'
      $('v-lat').focus()
    },
    { enableHighAccuracy: true, timeout: 15000 }
  )
}

$('v-foto').onchange = async () => {
  const archivo = $('v-foto').files[0]
  $('err-foto').textContent = ''
  if (!archivo) return
  try {
    fotoNueva = await reducirArchivo(archivo)
    quitarFoto = false
    mostrarFoto(fotoNueva)
  } catch (err) {
    fotoNueva = null
    $('err-foto').textContent = 'No se pudo usar la foto: ' + err.message
  }
}
$('b-quitar-foto').onclick = () => {
  fotoNueva = null
  quitarFoto = true
  $('v-foto').value = ''
  mostrarFoto(null)
  $('v-foto').focus()
}

const CAMPOS = {
  material_predominante: 'v-material',
  estado_estructural: 'v-estado',
  tipo_ocupacion: 'v-ocupacion',
  estado_seguimiento: 'v-seguimiento',
  latitud: 'v-lat',
  longitud: 'v-lon',
  observaciones: 'v-obs',
  foto: 'v-foto'
}

function mostrarErroresVisita(porCampo) {
  limpiarErrores($('f-visita'))
  const resumen = $('resumen-errores')
  resumen.replaceChildren()
  const titulo = document.createElement('strong')
  titulo.textContent = 'Revisa estos datos:'
  resumen.append(titulo)
  const ul = document.createElement('ul')
  let primero = null
  for (const [campo, msgs] of Object.entries(porCampo)) {
    const id = CAMPOS[campo]
    for (const m of msgs) {
      const li = document.createElement('li')
      li.textContent = m
      ul.append(li)
    }
    const p = $(id ? 'err-' + campo : 'resumen-errores')
    if (id) {
      p.textContent = msgs.join(' ')
      $(id).setAttribute('aria-invalid', 'true')
      primero = primero || $(id)
    }
  }
  resumen.append(ul)
  resumen.hidden = false
  resumen.focus()
}

$('f-visita').onsubmit = async (e) => {
  e.preventDefault()
  const valores = {
    id_inmueble: inmuebleActual.id_inmueble,
    id_visita: visitaActual ? visitaActual.id_visita : undefined,
    material_predominante: $('v-material').value,
    estado_estructural: $('v-estado').value,
    tipo_ocupacion: $('v-ocupacion').value,
    estado_seguimiento: $('v-seguimiento').value,
    latitud: $('v-lat').value,
    longitud: $('v-lon').value,
    observaciones: $('v-obs').value,
    foto: fotoNueva || undefined,
    quitarFoto
  }
  try {
    const r = await conBoton(e.submitter, 'Guardando…', () => rpc('guardarVisita', { valores }))()
    if (!r.ok) return mostrarErroresVisita(r.porCampo)
    avisar(visitaActual ? 'Visita actualizada (versión nueva).' : 'Visita guardada en este equipo.')
    await abrirLista()
  } catch (err) {
    mostrarErroresVisita({ _general: [err.message] })
  }
}
$('v-cancelar').onclick = () => abrirLista()

// ---- Ajustes ----
function abrirAjustes() {
  $('aj-url').value = estado.ajustes.urlApi || URL_POR_DEFECTO
  $('aj-tecnico').value = estado.ajustes.tecnico || ''
  $('err-aj-url').textContent = ''
  mostrarVista('ajustes')
}
$('f-ajustes').onsubmit = async (e) => {
  e.preventDefault()
  const url = $('aj-url').value.trim()
  try {
    const u = new URL(url)
    if (u.protocol !== 'http:' && u.protocol !== 'https:') throw new Error('protocolo')
  } catch {
    $('err-aj-url').textContent = 'Escribe una dirección que empiece por http:// o https://.'
    return $('aj-url').focus()
  }
  await rpc('guardarAjustes', { urlApi: url, tecnico: $('aj-tecnico').value })
  await refrescarEstado()
  avisar('Ajustes guardados.')
}

// ---- Navegación ----
$('nav').onclick = async (e) => {
  const b = e.target.closest('button')
  if (!b) return
  avisar('')
  await refrescarEstado()
  if (b.dataset.vista === 'lista') {
    if (!estado.emparejado) {
      avisar('Primero empareja este equipo.', true)
      return abrirEmparejar()
    }
    await abrirLista()
  } else if (b.dataset.vista === 'emparejar') abrirEmparejar()
  else abrirAjustes()
}

// ---- Inicio ----
document.title = 'Visitas de campo ' + bridge.pkg().version
mostrarPendientes(0)
bridge.startWorker(PRINCIPAL)
Promise.race([esperarWorker, new Promise((r) => setTimeout(r, 5000))])
  .then(enrutar)
  .catch((err) => avisar('No se pudo iniciar: ' + err.message, true))
setInterval(async () => {
  if (estado && estado.emparejado && vistaActual === 'lista') {
    const antes = JSON.stringify(visitas)
    await cargarVisitas().catch(() => {})
    if (JSON.stringify(visitas) !== antes) dibujarLista() // solo si cambió algo, para no quitar el foco
  }
}, 15000)
