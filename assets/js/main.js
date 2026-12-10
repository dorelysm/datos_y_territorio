// Punto de entrada: decide qué layout se muestra dentro de <app>.
// El estado de sesión sale de GET /api/auth/yo (cookie HttpOnly), nunca del navegador.
import { shellLayout } from "./layouts/shell.js";
import { loginLayout } from "./layouts/login.js";
import { homeLayout } from "./layouts/home.js";
import { notFoundLayout } from "./layouts/notFound.js";
import { logout, yo } from "./services/api.js";

// El fondo se crea una sola vez; solo cambia el contenido de "outlet".
const outlet = shellLayout(document.querySelector("app"));

let usuario = null;
let views = new Map();

// Cualquier dirección que no sea esta lista muestra el error 404.
const knownHashes = ["", "#", "#/", "#/inicio", "#/ingreso"];
const knownPaths = ["/", "/index.html"];

function startSession(user) {
  usuario = user;
  views.clear();
  render(true);
}

async function endSession() {
  try {
    await logout();
  } catch {
    // aunque falle la llamada, se vuelve al ingreso
  }
  usuario = null;
  views.clear();
  render(true);
}

function sessionExpired() {
  if (!usuario) return;
  usuario = null;
  views.clear();
  render(true, "Tu sesión terminó, vuelve a ingresar.");
}

function focusHeading() {
  const h1 = outlet.querySelector("h1");
  if (h1) {
    h1.tabIndex = -1;
    h1.focus({ preventScroll: true });
  }
}

// Con `focus` se mueve el foco al título de la vista nueva (tras iniciar o cerrar sesión).
function render(focus = false, message = "") {
  // Se ignora la parte de consulta (?a=b) al comparar la ruta.
  const hash = location.hash.split("?")[0];
  const notFound = !knownPaths.includes(location.pathname) || !knownHashes.includes(hash);
  // La página 404 ya trae el logo en la tarjeta; se oculta el de la esquina.
  document.body.classList.toggle("pagina-404", notFound);

  if (notFound) {
    outlet.replaceChildren(notFoundLayout());
    return;
  }

  const route = usuario ? "#/inicio" : "#/ingreso";
  if (location.hash !== route) history.replaceState(null, "", route);

  if (usuario) {
    outlet.replaceChildren(homeLayout(usuario, endSession));
    if (focus) focusHeading();
    return;
  }
  if (!views.has(route)) views.set(route, loginLayout(startSession));
  outlet.replaceChildren(views.get(route));
  if (message) views.get(route).querySelector(".error").textContent = message;
  if (focus) focusHeading();
}

window.addEventListener("hashchange", () => render());
window.addEventListener("sesion-expirada", sessionExpired);

try {
  usuario = await yo();
} catch {
  usuario = null; // sin conexión: se muestra el ingreso y el error aparece al enviar
}
render();
