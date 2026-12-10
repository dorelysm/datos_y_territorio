// Pantalla de error 404: la dirección escrita no existe.
import { splitText } from "../components/splitText.js";

export function notFoundLayout() {
  const logo = document.createElement("img");
  logo.className = "tarjeta-logo";
  logo.src = "/assets/images/logo.png";
  logo.alt = "Datos y Territorios";

  const titulo = document.createElement("h1");
  titulo.className = "titulo-404";
  titulo.textContent = "ERROR 404";
  titulo.tabIndex = -1;

  const detalle = document.createElement("p");
  detalle.className = "detalle";
  detalle.textContent = "Algo anda mal: la página que buscas no existe.";

  const volver = document.createElement("a");
  volver.className = "boton";
  volver.href = "/";
  volver.textContent = "Volver al inicio";

  const tarjeta = document.createElement("div");
  tarjeta.className = "tarjeta";
  tarjeta.append(logo, titulo, detalle, volver);

  const view = document.createElement("div");
  view.className = "caja caja-404";
  view.append(tarjeta);

  splitText(titulo);
  // Se enfoca el título una vez montado para que el lector de pantalla lo anuncie.
  queueMicrotask(() => titulo.focus({ preventScroll: true }));
  return view;
}
