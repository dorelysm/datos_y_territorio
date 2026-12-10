# central (nodo central de la app de campo)

Proceso Node.js (22+) que cumple cuatro funciones para la app de campo (fase F8), apoyándose en `../nucleo`:

1. **Indexador P2P**: abre el registro de visitas (Autobase + Hyperbee) como escritor de arranque y lo replica por Hyperswarm.
2. **Emparejamiento**: atiende invitaciones de un solo uso (una por técnico) y agrega al técnico como escritor.
3. **Ingesta**: lee las versiones nuevas de visitas y las envía por lotes (hasta 200) a `POST {CAMPO_URL_API}/api/campo/visitas` con la cabecera `X-Campo-Token`.
4. **Unidad Hyperdrive de solo lectura** con las capas públicas (`zonas.geojson`, `cauces.geojson`, `eventos.geojson`) y `metadata.json` (fuente, fecha, licencia, nivel de agregación). Solo se consultan endpoints públicos de la API; nunca inmuebles ni datos de hogares (y si una capa trae propiedades de hogares o inmuebles, no se publica).

La foto nunca se envía a la API: solo `tiene_foto` y su SHA-256 (`foto_sha256`).

## Variables de entorno

| Variable | Uso |
|---|---|
| `CAMPO_URL_API` | URL base de la API. Debe ser `https`, salvo `http://127.0.0.1` o `http://localhost`. Obligatoria para `servir`. |
| `CAMPO_INGEST_TOKEN` | Token de servicio de la API (`CAMPO_INGEST_TOKEN` del servidor). Obligatorio para `servir`. Nunca se imprime. |
| `CAMPO_DIR` | Carpeta de datos (por defecto `./datos-central`, ignorada por git): bóveda, registro, unidad, cursor, invitaciones. |
| `CAMPO_FRASE` | Frase de paso de la bóveda de llaves. Si falta, se pide en la terminal sin eco. |
| `CAMPO_REFRESCO_MIN` | Minutos entre actualizaciones de la unidad Hyperdrive (por defecto 60). |

## Comandos

```
npm install
node index.js iniciar                           # crea la bóveda y el grupo; imprime el identificador público del grupo
node index.js invitar --tecnico <usuario>       # imprime la invitación (--horas N, por defecto 24; --reemplazar)
node index.js servir                            # proceso de larga duración (SIGINT/SIGTERM cierran de forma ordenada)
node index.js estado                            # conteos y llave de la unidad
```

- `invitar` no necesita red: guarda en `CAMPO_DIR/invitaciones.json` solo lo necesario para verificar la invitación (usuario, clave pública, vencimiento, estado), no la cadena que se imprime. El nodo en `servir` revisa el archivo cada pocos segundos, así que se puede invitar con el nodo en marcha. Cada invitación es de un solo uso y vence a las 24 h por defecto.
- `estado` lee el archivo `estado.json` que `servir` actualiza cada 5 s (no abre los almacenes, que están bloqueados mientras `servir` corre). Indica visitas en la vista, ingeridas, pendientes y rechazadas, y la llave de la unidad.
- Cursor de ingesta: `CAMPO_DIR/ingesta.json` (versiones confirmadas y rechazadas con su motivo). Las rechazadas no se reintentan. Las duplicadas cuentan como confirmadas. Ante error de red, 5xx o 503 se reintenta con retroceso exponencial y jitter (tope de 5 min). Un 401 detiene la ingesta con un mensaje de configuración.
- La bóveda (`boveda.json`) se cifra con la frase (Argon2id). Con una frase por variable de entorno, protéjala como cualquier secreto.

## Pruebas

Se ejecutan en Ubuntu (WSL) con Node 22, sin red pública (`hyperdht/testnet` y una API falsa con `node:http`):

```
npm test                    # un proceso de Node por archivo de test/ (brittle-node se cuelga en WSL)
node test/ingesta.js        # un solo archivo
```

Cargar los módulos desde `/mnt/c` tarda unos 40 s por proceso en WSL.

## Despliegue (Railway) y limitaciones

- Hyperswarm/HyperDHT necesitan **UDP saliente** (y NAT hole-punching). **No se ha probado en Railway**; si la plataforma no lo permite, el nodo no podrá emparejar ni replicar.
- El nodo necesita un volumen persistente para `CAMPO_DIR` (llaves, registro y cursor).
- Pendiente: publicar `plan.csv` en la unidad (ver TODO en `publicador.js`) y `pear seed` de la unidad.
- Una sola instancia por `CAMPO_DIR` (los almacenes se bloquean).
