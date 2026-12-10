// Teru en SVG, centrado en (0,0) y pensado para un círculo de radio 100.
// Es el mismo dibujo en todas las escenas; solo cambian escala, posición y gestos.

const TINTA = "#2E2522";
const CREMA = "#EBCFAE";
const BEIGE = "#DDBB8E";
const CAFE = "#8A5A2B";
const ROSA = "#EC8D7C";
const ANILLO = "#E0563C";

// Plumas del collar: [x, y, inclinación]
const COLLAR = [
  [-48, 48, 38], [48, 48, -38], [-30, 58, 22], [30, 58, -22], [-11, 64, 8], [11, 64, -8],
];

/**
 * parpadeo: 0 ojo abierto, 1 cerrado. pico: 0 cerrado, 1 abierto.
 * giro: grados de la cabeza. mirada: desplazamiento de las pupilas.
 * plumas: grados de balanceo del collar. asentir: píxeles hacia abajo.
 */
export function AveTeru({ parpadeo = 0, pico = 0, giro = 0, mirada = 0, plumas = 0, asentir = 0 }) {
  return (
    <g>
      {/* Alas */}
      <path d="M-34 52C-82 56-104 88-108 130L-20 130Z" fill={CAFE} />
      <path d="M34 52C82 56 104 88 108 130L20 130Z" fill={CAFE} />
      <path d="M-52 78Q-74 96-80 124M52 78Q74 96 80 124" fill="none" stroke="#6B431D" strokeWidth="5" strokeLinecap="round" />

      {/* Cuerpo y cuello */}
      <path d="M-30 20Q-34 84-46 130H46Q34 84 30 20Z" fill={CREMA} />

      {/* Collar */}
      {COLLAR.map(([x, y, angulo], i) => (
        <path
          key={i}
          d="M-13 0C-15 20-6 32 0 40C6 32 15 20 13 0Z"
          fill={i % 2 ? BEIGE : "#F0DDBF"}
          stroke="#B98F5E"
          strokeWidth="1.5"
          transform={`translate(${x} ${y}) rotate(${angulo + plumas * (i % 2 ? 1 : -1)})`}
        />
      ))}

      {/* Cabeza */}
      <g transform={`translate(0 ${asentir}) rotate(${giro} 0 40)`}>
        <path d="M0-76C40-76 58-50 58-14C58 8 64 22 62 34C58 52 28 52 12 48C4 62-4 62-12 48C-28 52-58 52-62 34C-64 22-58 8-58-14C-58-50-40-76 0-76Z" fill={CREMA} />
        <g fill="#C99C6B">
          <ellipse cx="-44" cy="22" rx="2" ry="5" transform="rotate(30 -44 22)" />
          <ellipse cx="-34" cy="32" rx="1.8" ry="4" transform="rotate(30 -34 32)" />
          <ellipse cx="43" cy="20" rx="2" ry="5" transform="rotate(-30 43 20)" />
          <ellipse cx="33" cy="33" rx="1.8" ry="4" transform="rotate(-30 33 33)" />
        </g>

        {/* Cara negra */}
        <path d="M-27-54Q0-63 27-54C26-34 17-24 19-4C23 14 15 36 8 46Q0 56-8 46C-15 36-23 14-19-4C-17-24-26-34-27-54Z" fill={TINTA} />

        {/* Ojos */}
        {[-35, 35].map((x) => (
          <g key={x} transform={`translate(${x} -30) scale(1 ${1 - 0.92 * parpadeo})`}>
            <ellipse rx="13" ry="16" fill={ANILLO} />
            <ellipse cx={mirada} rx="7" ry="9.5" fill={TINTA} />
            <circle cx={mirada + 2.5} cy="-3.5" r="2.6" fill="#fff" />
          </g>
        ))}

        {/* Pico: la parte de abajo baja al abrirse */}
        <path d={`M-13 6Q0 ${22 + pico * 22} 13 6Z`} fill="#5A1A16" />
        <g transform={`translate(0 ${pico * 11})`}>
          <path d="M-12 14Q-4 30 0 34Q4 30 12 14Q0 22-12 14Z" fill="#C96A5C" />
        </g>
        <path d="M0-19C11-19 12-9 26-2Q29 3 22 7C14 9 8 18 0 25C-8 18-14 9-22 7Q-29 3-26-2C-12-9-11-19 0-19Z" fill={ROSA} />
        <g fill="#B4574A">
          <ellipse cx="-8" cy="-1" rx="1.6" ry="4" transform="rotate(20 -8 -1)" />
          <ellipse cx="8" cy="-1" rx="1.6" ry="4" transform="rotate(-20 8 -1)" />
        </g>
      </g>
    </g>
  );
}
