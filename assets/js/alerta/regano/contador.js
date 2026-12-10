// Cuenta las consultas sin sesión y muestra el regaño. JavaScript sin librerías.
import plantilla from "./tarjeta.html?raw";
import imagen from "../../../images/teru-regaño.png";
import "./regano.css";

// ===== AJUSTES =====
const LIMITE = 5; // consultas sin sesión antes del regaño
const REPETIR_EN_CADA_CONSULTA = true; // false: solo sale una vez, en la consulta número LIMITE
const CLAVE = "consultas_sin_sesion";
// RUTA DE LAS IMÁGENES. Van codificadas por la "ñ" del nombre.
export const IMG_REGANO = encodeURI(decodeURI(imagen));
export const IMG_NORMAL = IMG_REGANO; // cambiar si hay otro dibujo para antes del regaño

// Precarga para que el cambio de imagen no parpadee.
for (const src of [IMG_NORMAL, IMG_REGANO]) new Image().src = src;

let haySesion = false;
let respaldo = 0; // se usa si el navegador no deja usar localStorage

function leer() {
  try {
    return Math.max(Number(localStorage.getItem(CLAVE)) || 0, respaldo);
  } catch {
    return respaldo;
  }
}

function guardar(total) {
  respaldo = total;
  try {
    localStorage.setItem(CLAVE, String(total));
  } catch {
    // Sin almacenamiento: el contador dura lo que dure la pestaña.
  }
}

/** Avisa si hay sesión iniciada. Al iniciarla, el contador vuelve a 0. */
export function marcarSesion(activa) {
  haySesion = activa;
  if (activa) guardar(0);
}

/** Se llama en cada consulta enviada. */
export function registrarConsulta() {
  if (haySesion) return;
  const total = leer() + 1;
  guardar(total);
  if (REPETIR_EN_CADA_CONSULTA ? total >= LIMITE : total === LIMITE) mostrarRegano(total);
}

function mostrarRegano(total) {
  if (document.querySelector("dialog.regano")) return;
  const molde = document.createElement("template");
  molde.innerHTML = plantilla;
  const ventana = molde.content.querySelector("dialog");
  ventana.querySelector('[data-img="normal"]').src = IMG_NORMAL;
  ventana.querySelector('[data-img="regano"]').src = IMG_REGANO;
  ventana.querySelector("[data-total]").textContent = total;

  ventana.addEventListener("click", (e) => {
    const accion = e.target.closest("[data-accion]")?.dataset.accion;
    if (!accion) return;
    ventana.close();
    if (accion === "ingresar") location.hash = "#/ingreso";
  });
  // "close" también se dispara con la tecla Escape.
  ventana.addEventListener("close", () => ventana.remove());

  document.body.append(ventana);
  ventana.showModal();
  ventana.querySelector('[data-accion="entendido"]').focus();
}
