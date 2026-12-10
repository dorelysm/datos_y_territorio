// Pantalla que se ve con la sesión iniciada. Los datos vienen de /api/auth/yo.
import { aceptarAviso } from "../services/api.js";

export function homeLayout(usuario, onLogout) {
  const nombre = document.createElement("p");
  nombre.className = "nombre";
  nombre.textContent = usuario.username;

  const detalle = document.createElement("p");
  detalle.className = "detalle";
  detalle.textContent = `Rol: ${usuario.rol}`;

  const salir = document.createElement("button");
  salir.type = "button";
  salir.className = "boton";
  salir.textContent = "Cerrar sesión";
  salir.addEventListener("click", onLogout);

  const titulo = document.createElement("h1");
  titulo.textContent = "BIENVENIDO";

  const tarjeta = document.createElement("div");
  tarjeta.className = "tarjeta";
  tarjeta.append(titulo, nombre, detalle);

  if (!usuario.aviso_aceptado_en) {
    const aviso = document.createElement("p");
    aviso.className = "detalle";
    aviso.textContent = "Aún no has aceptado el aviso de privacidad.";
    const aceptar = document.createElement("button");
    aceptar.type = "button";
    aceptar.className = "boton";
    aceptar.textContent = "Aceptar aviso de privacidad";
    aceptar.addEventListener("click", async () => {
      aceptar.disabled = true;
      try {
        usuario.aviso_aceptado_en = (await aceptarAviso()).aviso_aceptado_en;
        aviso.remove();
        aceptar.remove();
      } catch (problem) {
        aviso.textContent = problem.message;
        aceptar.disabled = false;
      }
    });
    tarjeta.append(aviso, aceptar);
  }

  tarjeta.append(salir);
  const view = document.createElement("div");
  view.className = "caja";
  view.append(tarjeta);
  return view;
}
