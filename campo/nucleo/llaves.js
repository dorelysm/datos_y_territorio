'use strict'
// Bóveda local de llaves (NFR-019): las llaves viven cifradas con una llave derivada de la frase del técnico.
const fs = require('fs')
const path = require('path')
const b4a = require('b4a')
const sodium = require('sodium-universal')

const ARCHIVO = 'boveda.json'
const FORMATO = 1
const MAX_MEMLIMIT = 1024 * 1024 * 1024
const AD = b4a.from('campo-boveda-v1')

function derivar (frase, sal, opslimit, memlimit) {
  const llave = b4a.alloc(sodium.crypto_aead_xchacha20poly1305_ietf_KEYBYTES)
  sodium.crypto_pwhash(llave, b4a.from(frase, 'utf-8'), sal, opslimit, memlimit, sodium.crypto_pwhash_ALG_ARGON2ID13)
  return llave
}

function cifrar (contenido, frase, opslimit, memlimit) {
  const sal = b4a.alloc(sodium.crypto_pwhash_SALTBYTES)
  const nonce = b4a.alloc(sodium.crypto_aead_xchacha20poly1305_ietf_NPUBBYTES)
  sodium.randombytes_buf(sal)
  sodium.randombytes_buf(nonce)
  const llave = derivar(frase, sal, opslimit, memlimit)
  const claro = b4a.from(JSON.stringify(contenido))
  const cifrado = b4a.alloc(claro.byteLength + sodium.crypto_aead_xchacha20poly1305_ietf_ABYTES)
  sodium.crypto_aead_xchacha20poly1305_ietf_encrypt(cifrado, claro, AD, null, nonce, llave)
  sodium.sodium_memzero(llave)
  sodium.sodium_memzero(claro)
  return {
    formato: FORMATO,
    kdf: 'argon2id13',
    opslimit,
    memlimit,
    sal: b4a.toString(sal, 'hex'),
    nonce: b4a.toString(nonce, 'hex'),
    cifrado: b4a.toString(cifrado, 'hex')
  }
}

function validarFrase (frase) {
  if (typeof frase !== 'string' || frase.length < 8) throw new Error('La frase de paso debe tener al menos 8 caracteres.')
}

function nuevoAleatorio (n = 32) {
  const x = b4a.alloc(n)
  sodium.randombytes_buf(x)
  return x
}

function guardar (dir, contenido, frase, ops, mem) {
  fs.mkdirSync(dir, { recursive: true })
  const destino = path.join(dir, ARCHIVO)
  const tmp = destino + '.tmp'
  fs.writeFileSync(tmp, JSON.stringify(cifrar(contenido, frase, ops, mem)), { mode: 0o600 })
  fs.renameSync(tmp, destino)
}

function aBuffers (c) {
  return {
    primaryKey: b4a.from(c.primaryKey, 'hex'),
    encryptionKey: b4a.from(c.encryptionKey, 'hex'),
    llaveEnvoltura: b4a.from(c.llaveEnvoltura, 'hex'),
    bootstrap: c.bootstrap || null
  }
}

/**
 * Crea la bóveda en `dir` con llaves nuevas (o las dadas: encryptionKey, bootstrap).
 * Parámetros Argon2id por defecto: «moderate» de libsodium; `opciones` permite bajarlos (solo pruebas).
 * @returns {{primaryKey, encryptionKey, llaveEnvoltura, bootstrap}}
 */
function crearBoveda (dir, frase, opciones = {}) {
  validarFrase(frase)
  if (fs.existsSync(path.join(dir, ARCHIVO))) throw new Error('Ya existe una bóveda en esta carpeta.')
  const ops = opciones.opslimit ?? sodium.crypto_pwhash_OPSLIMIT_MODERATE
  const mem = opciones.memlimit ?? sodium.crypto_pwhash_MEMLIMIT_MODERATE
  const contenido = {
    primaryKey: b4a.toString(nuevoAleatorio(), 'hex'),
    encryptionKey: b4a.toString(opciones.encryptionKey || nuevoAleatorio(), 'hex'),
    llaveEnvoltura: b4a.toString(nuevoAleatorio(), 'hex'),
    bootstrap: opciones.bootstrap || null
  }
  guardar(dir, contenido, frase, ops, mem)
  return aBuffers(contenido)
}

/** Abre la bóveda. Frase incorrecta o archivo alterado -> Error en español. */
function abrirBoveda (dir, frase) {
  const ruta = path.join(dir, ARCHIVO)
  if (!fs.existsSync(ruta)) throw new Error('No hay bóveda de llaves en esta carpeta.')
  let f
  try { f = JSON.parse(fs.readFileSync(ruta, 'utf-8')) } catch { throw new Error('La bóveda de llaves está dañada.') }
  const ok = f && f.formato === FORMATO && f.kdf === 'argon2id13' && Number.isInteger(f.opslimit) &&
    Number.isInteger(f.memlimit) && f.opslimit >= 1 && f.memlimit >= 8192 && f.memlimit <= MAX_MEMLIMIT &&
    typeof f.sal === 'string' && typeof f.nonce === 'string' && typeof f.cifrado === 'string'
  if (!ok) throw new Error('La bóveda de llaves está dañada o tiene un formato no soportado.')
  const sal = b4a.from(f.sal, 'hex')
  const nonce = b4a.from(f.nonce, 'hex')
  const cifrado = b4a.from(f.cifrado, 'hex')
  if (sal.byteLength !== sodium.crypto_pwhash_SALTBYTES ||
      nonce.byteLength !== sodium.crypto_aead_xchacha20poly1305_ietf_NPUBBYTES ||
      cifrado.byteLength <= sodium.crypto_aead_xchacha20poly1305_ietf_ABYTES) {
    throw new Error('La bóveda de llaves está dañada o tiene un formato no soportado.')
  }
  const llave = derivar(String(frase), sal, f.opslimit, f.memlimit)
  const claro = b4a.alloc(cifrado.byteLength - sodium.crypto_aead_xchacha20poly1305_ietf_ABYTES)
  try {
    sodium.crypto_aead_xchacha20poly1305_ietf_decrypt(claro, null, cifrado, AD, nonce, llave)
  } catch {
    throw new Error('Frase de paso incorrecta o bóveda alterada.')
  } finally { sodium.sodium_memzero(llave) }
  const contenido = JSON.parse(b4a.toString(claro))
  sodium.sodium_memzero(claro)
  return aBuffers(contenido)
}

/**
 * Guarda la llave de arranque (bootstrap, hex) del grupo en la bóveda. Reescribe el archivo con la
 * misma frase y los mismos parámetros. Con `encryptionKey` (Buffer) también reemplaza la llave de grupo:
 * se usa tras emparejar, cuando el grupo entrega su propia llave.
 */
function guardarBootstrap (dir, frase, bootstrap, encryptionKey = null) {
  const actual = abrirBoveda(dir, frase)
  const f = JSON.parse(fs.readFileSync(path.join(dir, ARCHIVO), 'utf-8'))
  guardar(dir, {
    primaryKey: b4a.toString(actual.primaryKey, 'hex'),
    encryptionKey: b4a.toString(encryptionKey || actual.encryptionKey, 'hex'),
    llaveEnvoltura: b4a.toString(actual.llaveEnvoltura, 'hex'),
    bootstrap
  }, frase, f.opslimit, f.memlimit)
}

module.exports = { crearBoveda, abrirBoveda, guardarBootstrap }
