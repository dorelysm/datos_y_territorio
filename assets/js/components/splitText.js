// Animación "Split Text" de React Bits (reactbits.dev), adaptada a JavaScript puro:
// cada letra sube y aparece, una después de otra (se desactiva con "reducir movimiento").
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function splitText(element) {
  if (reducedMotion()) return; // el texto queda tal cual, sin animar
  const text = element.textContent;
  // El lector de pantalla lee la frase completa, no letra por letra.
  element.setAttribute("aria-label", text);
  element.textContent = "";

  [...text].forEach((char, i) => {
    const letter = document.createElement("span");
    letter.className = "letra";
    letter.setAttribute("aria-hidden", "true");
    letter.style.setProperty("--i", i);
    // Espacio no separable: un inline-block con un espacio normal queda sin ancho.
    letter.textContent = char === " " ? " " : char;
    element.append(letter);
  });
}
