# Territorio Previene: registro e inicio de sesión

SPA en React (Vite) con un servidor en Node. Requiere Node.js 20.19 o superior.

```bash
npm install    # solo la primera vez
npm start      # compila y levanta el servidor
```

Para agregar componentes de React Bits:

```bash
npx shadcn@latest add @react-bits/StarBorder-JS-CSS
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
    main.jsx            Rutas: decide qué layout mostrar
    layouts/            shell, register, login, home, admin, notFound
    components/         authForm, tiles, splash, splitText, StarBorder
    services/           api (servidor), storage (navegador)
```

## Dónde se guardan los datos

- `data/users.json`: usuarios y cada inicio de sesión. La contraseña se guarda solo como hash.
- `localStorage` del navegador: sesión activa y los últimos 20 inicios.

La sesión es local y sirve para esta primera versión: el servidor todavía no emite
tokens, así que no debe usarse para proteger datos reales.

La fuente Artisual Deco incluida es de uso personal únicamente.
