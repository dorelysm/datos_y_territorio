# nucleo (app de campo)

Librería JavaScript (CommonJS, Node 22, compatible con Bare) de la capa de datos P2P de la app de campo (fase F8).

- `esquema.js`: esquema de la visita y `validarVisita(v, listas)` con mensajes en español (FR-043); `huellaFoto`.
- `registro.js`: Autobase multiescritor cifrado + vista Hyperbee (`visitas/<id>/<version>`, `actual/<id>`); solo agrega versiones (DR-004), sin duplicados (FR-044), `pendientesDeSincronizar()` (NFR-013).
- `llaves.js`: bóveda local cifrada con la frase del técnico (Argon2id + XChaCha20-Poly1305) (NFR-019).
- `emparejamiento.js`: invitaciones de un solo uso (24 h) con blind-pairing; `unirse` devuelve `{bootstrap, encryptionKey}`.
- `red.js`: Hyperswarm para replicar el registro (acepta `bootstrap` DHT para pruebas locales).

## Pruebas

Se ejecutan en Ubuntu (WSL) con Node 22; no usan la red pública (usan `hyperdht/testnet` o streams directos).

```
npm install
npm test        # ejecuta cada archivo de test/ con brittle (~1.5 min)
node test/convergencia.js   # un solo archivo
```

`npm test` usa `scripts/ejecutar-pruebas.js` en vez de `brittle-node`, que se cuelga en este entorno.
