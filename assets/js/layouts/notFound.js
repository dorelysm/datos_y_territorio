// Pantalla de error 404: la dirección escrita no existe.
import { splitText } from "../components/splitText.js";

export function notFoundLayout() {
  const view = document.createElement("div");
  view.className = "caja caja-404";
  view.innerHTML = `
    <div class="tarjeta" role="alert">
      <img class="tarjeta-logo" src="/assets/images/logo.png" alt="Datos y Territorios">
      <h1 class="titulo-404">ERROR 404</h1>
      <p class="detalle">Algo anda mal: la página que buscas no existe.</p>
      <a class="boton" href="/">Volver al inicio</a>
    </div>
  `;
  splitText(view.querySelector("h1"));

  return view;
}
