// Pantalla que se ve con la sesión iniciada.
import { getLoginHistory } from "../services/storage.js";

export function homeLayout(session, onLogout) {
  const view = document.createElement("div");
  view.className = "caja";
  view.innerHTML = `
    <div class="tarjeta">
      <h1>BIENVENIDO</h1>
      <p class="nombre"></p>
      <p class="detalle"></p>
      <button type="button" class="boton">Cerrar sesión</button>
    </div>
  `;

  // textContent evita que lo escrito por el usuario se interprete como HTML.
  view.querySelector(".nombre").textContent = session.user.nombre;
  const date = new Date(session.loginAt).toLocaleString("es-CO");
  view.querySelector(".detalle").textContent =
    `Sesión iniciada: ${date} · Inicios guardados en este navegador: ${getLoginHistory().length}`;
  view.querySelector("button").addEventListener("click", onLogout);

  return view;
}
