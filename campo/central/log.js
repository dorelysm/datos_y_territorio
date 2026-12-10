'use strict'
// Bitácora a consola. Reemplaza los secretos conocidos por «***» antes de imprimir.
function crearLog (secretos = () => []) {
  const limpiar = (texto) => {
    let s = String(texto)
    for (const x of secretos()) if (x && x.length >= 4) s = s.split(x).join('***')
    return s
  }
  const linea = (nivel, msg) => `${new Date().toISOString()} [${nivel}] ${limpiar(msg)}`
  return {
    info: (m) => console.log(linea('info', m)),
    aviso: (m) => console.warn(linea('aviso', m)),
    error: (m) => console.error(linea('error', m)),
    limpiar
  }
}
module.exports = { crearLog }
