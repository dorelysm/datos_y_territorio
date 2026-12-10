// Animación "Split Text" de React Bits (reactbits.dev), adaptada a JavaScript puro:
// cada letra sube y aparece, una después de otra.

// La versión de prueba de Artisual Deco no trae números (muestra un aviso de licencia).
// El 4 se dibuja con trazos del mismo estilo y como 0 se usa la letra O.
const FOUR = `
  <svg class="cifra" viewBox="0 0 66 100" fill="currentColor">
    <path d="M40 0h18v100H40zM40 0h9L9 68H0zM0 66h66v7H0z"/>
  </svg>`;

export function splitText(element) {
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
    if (char === "4") letter.innerHTML = FOUR;
    else if (char === "0") letter.textContent = "O";
    else letter.textContent = char === " " ? " " : char;
    element.append(letter);
  });
}
