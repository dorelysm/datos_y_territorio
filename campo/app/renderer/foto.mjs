// Reducción de la foto en el equipo (FR-043): JPEG de 300 KB como máximo.
export const MAX_BYTES = 300 * 1024
export const LADO_MAX = 1600

/** Tamaño de destino que conserva la proporción y no pasa de `ladoMax` por el lado largo. */
export function escalar(ancho, alto, ladoMax = LADO_MAX) {
  const mayor = Math.max(ancho, alto)
  if (mayor <= ladoMax) return { ancho, alto }
  const f = ladoMax / mayor
  return { ancho: Math.max(1, Math.round(ancho * f)), alto: Math.max(1, Math.round(alto * f)) }
}

/** Bytes que ocupa un texto base64. */
export function bytesDeBase64(b64) {
  const relleno = b64.endsWith('==') ? 2 : b64.endsWith('=') ? 1 : 0
  return (b64.length / 4) * 3 - relleno
}

/**
 * Reduce por pasos (calidad y luego tamaño) hasta que `codificar(ancho, alto, calidad)` -> base64 quepa en `max`.
 * `codificar` es la parte que depende del navegador (canvas), así la lógica se prueba sin él.
 * @returns {Promise<{base64: string, ancho: number, alto: number, calidad: number}|null>} null si no se logra
 */
export async function reducirHasta(ancho, alto, codificar, max = MAX_BYTES) {
  let { ancho: a, alto: h } = escalar(ancho, alto)
  for (let ronda = 0; ronda < 8; ronda++) {
    for (const calidad of [0.8, 0.65, 0.5, 0.35]) {
      const base64 = await codificar(a, h, calidad)
      if (bytesDeBase64(base64) <= max) return { base64, ancho: a, alto: h, calidad }
    }
    a = Math.max(1, Math.round(a * 0.75))
    h = Math.max(1, Math.round(h * 0.75))
  }
  return null
}

/** Lee un archivo de imagen y devuelve el JPEG reducido en base64 (solo navegador). */
export async function reducirArchivo(archivo) {
  const mapa = await createImageBitmap(archivo)
  const lienzo = document.createElement('canvas')
  const r = await reducirHasta(mapa.width, mapa.height, async (a, h, calidad) => {
    lienzo.width = a
    lienzo.height = h
    const ctx = lienzo.getContext('2d')
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, a, h)
    ctx.drawImage(mapa, 0, 0, a, h)
    const url = lienzo.toDataURL('image/jpeg', calidad)
    return url.slice(url.indexOf(',') + 1)
  })
  mapa.close()
  if (!r) throw new Error('No se pudo reducir la foto a 300 KB.')
  return r.base64
}
