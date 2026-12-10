# App de campo (Pear / Electron)

App de escritorio para que los técnicos registren visitas a inmuebles **sin conexión** y las compartan entre pares (P2P). Está hecha con Electron y `pear-runtime`, a partir de la plantilla [`holepunchto/hello-pear-electron`](https://github.com/holepunchto/hello-pear-electron) (commit `ed067ea`, 17 de noviembre de 2026). La plantilla no declara licencia; solo se tomó su estructura (`electron/`, `workers/`, `forge.config.js`, `build/`).

- `electron/`: proceso principal (ventana, tubería hacia el worker y descarga de la lista desde la API).
- `workers/main.js`: worker de **Bare**; ejecuta `nucleo-campo` (`../nucleo`) y el actualizador `pear://`.
- `renderer/`: interfaz en español (HTML + CSS + JS); habla con el worker por `window.bridge`.
- `lib/`: lógica sin interfaz y con pruebas: `servicio.js` (bóveda, emparejamiento, visitas), `lista.js` (lista cifrada), `api.js` (cliente de la API), `formulario.js` (formulario a visita).

## Requisitos

- Windows 11 con WSL2 y Ubuntu (la interfaz se ve con WSLg), o Linux/macOS.
- Node 22 (con nvm) y npm. Pear: `npm i -g pear`.
- Para actualizar la lista, la API en marcha (por defecto `http://127.0.0.1:8000`) y un usuario con rol técnico con zonas asignadas.

## Correr en WSL

```bash
source ~/.nvm/nvm.sh
cd /mnt/c/Users/<usuario>/Documents/Hackaton_ciudades_inteligentes/campo/app
npm install --ignore-scripts=true
npm run install:electron     # descarga el binario de Electron para Linux
npm start                    # modo desarrollo, sin actualizaciones
npm start -- --storage /tmp/campo-b   # segunda instancia con otra carpeta de datos
npm test                     # pruebas (brittle, un archivo por proceso)
```

Importante: ejecuta `npm` con el Node de Ubuntu (`which node` debe apuntar a `~/.nvm`). Si usas el npm de Windows se instala el Electron de Windows.

Los datos (bóveda, almacén, lista cifrada) quedan en `<carpeta de datos>/app-storage`. En desarrollo la carpeta de datos es `/tmp/pear/CampoApp` (o la de `--storage`).

## Uso

1. **Primera vez**: crea una frase de paso (mínimo 12 caracteres). No se puede recuperar y nunca se guarda.
2. **Emparejar**: la persona administradora te entrega una invitación (texto, de un solo uso, vence en 24 h). Pégala en *Emparejar*; al terminar aparece «Emparejado» y el identificador corto del grupo.
3. **Actualizar lista**: *Visitas* > «Actualizar lista». Escribe usuario y clave del técnico (no se guardan); la app inicia sesión, descarga `GET /api/campo/mi-lista` y cierra la sesión. La lista y las listas cerradas quedan cifradas en el equipo. Cambia la dirección de la API en *Ajustes*.
4. **Registrar visita**: botón «Registrar visita» en cada inmueble. Se pueden editar visitas; cada edición crea una versión nueva y el historial queda visible.
5. **Estado**: arriba se ve cuántos equipos están conectados y cuántas visitas están pendientes de sincronizar.

## Publicar con `pear://` (T-68)

El enlace ya está creado con `pear touch` y puesto en `package.json` (`"upgrade"`). **Publicar es una acción externa: la hace una persona, no un agente.**

```bash
# 1. Probar sin publicar
pear stage --dry-run pear://<enlace-de-package.json> .

# 2. Subir la versión (necesita Pear instalado y la llave de este proyecto)
pear stage pear://<enlace-de-package.json> .

# 3. Mantenerla disponible para los demás equipos (dejar corriendo, p. ej. en un servidor)
pear seed pear://<enlace-de-package.json>
```

Antes de lanzar a producción, `pear provision` y `pear multisig` (ver el README de la plantilla) usan `pear.json`, que aquí no se copió. Para instalar el paquete, `npm run make` genera los instaladores (`out/make/`) y las instalaciones con actualizaciones activas reciben las versiones nuevas por P2P. En desarrollo `npm start` desactiva las actualizaciones.

## Limitaciones conocidas

- `pendientesDeSincronizar()` da un número; la marca «Pendiente de sincronizar» por visita es una heurística (las versiones propias más recientes).
- El GPS de Electron en Linux/Windows suele no estar disponible (sin clave de Google); entonces se escriben latitud y longitud a mano.
- Sin firma de instaladores. El enlace `pear://` es de desarrollo hasta hacer `provision`.
