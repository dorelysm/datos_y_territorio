'use strict'
// Lista de visitas descargada, guardada cifrada para trabajar sin conexión (NFR-019).
// Se cifra con XChaCha20-Poly1305 con una subllave derivada de la llave de envoltura de la bóveda,
// así que solo se lee con la frase del técnico.
const fs = require('fs')
const path = require('path')
const b4a = require('b4a')
const sodium = require('sodium-universal')

const ARCHIVO = 'lista.enc'
const CONTEXTO = b4a.from('campo-lista-v1')
const N = sodium.crypto_aead_xchacha20poly1305_ietf_NPUBBYTES
const A = sodium.crypto_aead_xchacha20poly1305_ietf_ABYTES

function subllave (llaveEnvoltura) {
  const k = b4a.alloc(sodium.crypto_aead_xchacha20poly1305_ietf_KEYBYTES)
  sodium.crypto_generichash(k, CONTEXTO, llaveEnvoltura)
  return k
}

/** Guarda `lista` ({tecnico, inmuebles, listas, descargada}) cifrada en `dir/lista.enc`. */
function guardarLista (dir, llaveEnvoltura, lista) {
  const llave = subllave(llaveEnvoltura)
  const claro = b4a.from(JSON.stringify(lista))
  const salida = b4a.alloc(N + claro.byteLength + A)
  const nonce = salida.subarray(0, N)
  sodium.randombytes_buf(nonce)
  sodium.crypto_aead_xchacha20poly1305_ietf_encrypt(salida.subarray(N), claro, CONTEXTO, null, nonce, llave)
  sodium.sodium_memzero(llave)
  sodium.sodium_memzero(claro)
  fs.mkdirSync(dir, { recursive: true })
  const destino = path.join(dir, ARCHIVO)
  fs.writeFileSync(destino + '.tmp', salida, { mode: 0o600 })
  fs.renameSync(destino + '.tmp', destino)
}

/** Lee la lista guardada, o null si no hay. Lanza Error si el archivo está alterado o la llave no corresponde. */
function leerLista (dir, llaveEnvoltura) {
  const ruta = path.join(dir, ARCHIVO)
  if (!fs.existsSync(ruta)) return null
  const datos = b4a.from(fs.readFileSync(ruta))
  if (datos.byteLength <= N + A) throw new Error('La lista guardada está dañada.')
  const llave = subllave(llaveEnvoltura)
  const claro = b4a.alloc(datos.byteLength - N - A)
  try {
    sodium.crypto_aead_xchacha20poly1305_ietf_decrypt(claro, null, datos.subarray(N), CONTEXTO, datos.subarray(0, N), llave)
  } catch {
    throw new Error('La lista guardada está dañada o no corresponde a esta bóveda.')
  } finally { sodium.sodium_memzero(llave) }
  try { return JSON.parse(b4a.toString(claro)) } finally { sodium.sodium_memzero(claro) }
}

module.exports = { guardarLista, leerLista, ARCHIVO }
