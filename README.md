# Territorio Previene: registro e inicio de sesión

SPA en HTML, CSS y JavaScript, sin dependencias. Requiere Node.js 18 o superior.

```bash
npm start
```

Abre http://localhost:3000 (abrir `index.html` con doble clic no funciona).

## Estructura

```
index.html              Solo contiene <app>
server.js               Entrega la página y guarda los datos
data/users.json         Usuarios e inicios de sesión (se crea solo)
assets/
  css/styles.css
  fonts/                Tipografías
  images/               Imágenes
  js/
    main.js             Rutas: decide qué layout mostrar
    layouts/            shell, register, login, home
    components/         authForm, tiles
    services/           api (servidor), storage (navegador)
```

## Dónde se guardan los datos

- `data/users.json`: usuarios y cada inicio de sesión. La contraseña se guarda solo como hash.
- `localStorage` del navegador: sesión activa y los últimos 20 inicios.

La sesión es local y sirve para esta primera versión: el servidor todavía no emite
tokens, así que no debe usarse para proteger datos reales.

La fuente Artisual Deco incluida es de uso personal únicamente.
