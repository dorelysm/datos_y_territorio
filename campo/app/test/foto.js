'use strict'
const test = require('brittle')

test('escalar conserva la proporción y no agranda', async (t) => {
  const { escalar, bytesDeBase64, reducirHasta, MAX_BYTES } = await import('../renderer/foto.mjs')
  t.alike(escalar(4000, 3000), { ancho: 1600, alto: 1200 })
  t.alike(escalar(800, 600), { ancho: 800, alto: 600 })
  t.is(bytesDeBase64('AAAA'), 3)
  t.is(bytesDeBase64('AAA='), 2)

  // Codificador falso: el tamaño depende de la calidad y de los píxeles (como un JPEG real).
  const llamadas = []
  const codificar = async (a, h, q) => {
    llamadas.push([a, h, q])
    const bytes = Math.round(a * h * q * 0.5)
    return Buffer.alloc(bytes).toString('base64')
  }
  const r = await reducirHasta(4000, 3000, codificar)
  t.ok(r, 'logra reducir')
  t.ok(bytesDeBase64(r.base64) <= MAX_BYTES, 'cabe en 300 KB')
  t.ok(r.ancho <= 1600 && r.alto <= 1200)
  t.ok(llamadas.length > 1, 'probó varias calidades o tamaños')
  t.is(await reducirHasta(100, 100, async () => Buffer.alloc(MAX_BYTES + 10).toString('base64')), null, 'si nada cabe, null')
})
