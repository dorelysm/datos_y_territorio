// Franja de baldosas (rombos). Cada una sube y baja sobre su propio eje.
// Se crean de sobra para cubrir pantallas anchas; las que no caben se recortan.
const TILE_COUNT = 100;
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function createTiles() {
  const strip = document.createElement("div");
  strip.className = "baldosas";
  if (reducedMotion()) strip.classList.add("quieto");

  for (let i = 0; i < TILE_COUNT; i++) {
    const tile = document.createElement("span");
    tile.className = "baldosa";
    // El número de baldosa desfasa su animación y crea el efecto de ola.
    tile.style.setProperty("--i", i);
    strip.append(tile);
  }

  return strip;
}
