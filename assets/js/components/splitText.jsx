// Animación "Split Text" de React Bits (reactbits.dev):
// cada letra sube y aparece, una después de otra.

// La versión de prueba de Artisual Deco no trae números (muestra un aviso de licencia).
// El 4 se dibuja con trazos del mismo estilo y como 0 se usa la letra O.
const four = (
  <svg className="cifra" viewBox="0 0 66 100" fill="currentColor">
    <path d="M40 0h18v100H40zM40 0h9L9 68H0zM0 66h66v7H0z" />
  </svg>
);

// Espacio no separable: un inline-block con un espacio normal queda sin ancho.
const glyph = (char) => ({ 4: four, 0: "O", " ": "\u00a0" })[char] ?? char;

export function SplitText({ text, className }) {
  return (
    // El lector de pantalla lee la frase completa, no letra por letra.
    <h1 className={className} aria-label={text}>
      {[...text].map((char, i) => (
        <span key={i} className="letra" aria-hidden="true" style={{ "--i": i }}>
          {glyph(char)}
        </span>
      ))}
    </h1>
  );
}
