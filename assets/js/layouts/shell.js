// Estructura fija de la página: fondo, baldosas, edificio y zona de contenido.
import { createTiles } from "../components/tiles.js";

export function shellLayout(root) {
  root.innerHTML = `
    <div class="fondo" aria-hidden="true"></div>
    <img class="edificio" src="/assets/images/edificio.png" alt="">
    <a class="logo" href="#/"><img src="/assets/images/logo.png" alt="Datos y Territorios"></a>
    <main class="contenido"></main>
  `;
  root.querySelector(".fondo").append(createTiles());
  return root.querySelector(".contenido");
}
