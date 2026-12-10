'use strict'
// Ejecuta cada archivo de test/ en su propio proceso de Node (cada uno usa brittle y emite TAP).
// Se usa en lugar de `brittle-node test/*.js` porque ese ejecutor se queda colgado en este entorno (WSL sobre /mnt/c).
const { spawnSync } = require('child_process')
const fs = require('fs')
const path = require('path')

const dir = path.join(__dirname, '..', 'test')
const archivos = fs.readdirSync(dir).filter((f) => f.endsWith('.js')).sort()
let fallos = 0
for (const f of archivos) {
  console.log(`\n### ${f}`)
  const r = spawnSync(process.execPath, [path.join(dir, f), ...process.argv.slice(2)], { stdio: 'inherit' })
  if (r.status !== 0) { fallos++; console.log(`### FALLÓ ${f} (código ${r.status})`) }
}
console.log(fallos ? `\n${fallos} archivo(s) con fallos` : '\nTodas las pruebas pasaron')
process.exit(fallos ? 1 : 0)
