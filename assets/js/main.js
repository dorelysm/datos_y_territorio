// Punto de entrada: decide qué layout se muestra dentro de <app>.
import { shellLayout } from "./layouts/shell.js";
import { registerLayout } from "./layouts/register.js";
import { loginLayout } from "./layouts/login.js";
import { homeLayout } from "./layouts/home.js";
import { notFoundLayout } from "./layouts/notFound.js";
import { clearSession, getSession, saveSession } from "./services/storage.js";

// El fondo se crea una sola vez; solo cambia el contenido de "outlet".
const outlet = shellLayout(document.querySelector("app"));

const publicRoutes = {
  "#/registro": registerLayout,
  "#/ingreso": loginLayout,
};

// Cada formulario se crea una vez y se reutiliza, así no se pierde
// lo escrito al pasar de "registro" a "ingreso" y viceversa.
const views = new Map();

function startSession(user) {
  saveSession(user);
  views.clear();
  location.hash = "#/inicio";
}

function endSession() {
  clearSession();
  location.hash = "#/ingreso";
}

// Cualquier otra dirección muestra el error 404.
const knownHashes = ["", "#", "#/", "#/inicio", ...Object.keys(publicRoutes)];
const knownPaths = ["/", "/index.html"];

function render() {
  const notFound = !knownPaths.includes(location.pathname) || !knownHashes.includes(location.hash);
  // La página 404 ya trae el logo en la tarjeta; se oculta el de la esquina.
  document.body.classList.toggle("pagina-404", notFound);

  if (notFound) {
    outlet.replaceChildren(notFoundLayout());
    return;
  }

  const session = getSession();
  let route = location.hash;

  if (session) route = "#/inicio";
  else if (!publicRoutes[route]) route = "#/registro";

  if (location.hash !== route) history.replaceState(null, "", route);

  if (session) {
    outlet.replaceChildren(homeLayout(session, endSession));
    return;
  }

  if (!views.has(route)) views.set(route, publicRoutes[route](startSession));
  outlet.replaceChildren(views.get(route));
}

window.addEventListener("hashchange", render);
window.addEventListener("storage", render); // sesión abierta o cerrada en otra pestaña
render();
