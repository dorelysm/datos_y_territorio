// "Zona de riesgo de sedimentación": 4 escenas en 7 s, 24 fps, transiciones tipo swipe.
// Todo se dibuja a partir del segundo actual, así que se puede pausar y recorrer.
//
//   <SecuenciaSedimentacion onResponder={(r) => ...} />
import { useEffect, useRef, useState } from "react";
import { AveTeru } from "./AveTeru.jsx";
import "./sedimentacion.css";

const DURACION = 7;
const FPS = 24;

// Marcas para añadir después un "swoosh" en cada transición (segundos).
export const MARCAS_SWOOSH = [1.2, 2.4, 4.2];

const C = {
  vinotinto: "#7A1F1F",
  mostaza: "#C99A2E",
  crema: "#F5E08A",
  cafe: "#8A5A2B",
  beige: "#E9D8B4",
  pálido: "#FBF0B8",
  rosado: "#FFD6DC",
};

// ===== Curvas de animación =====
/** Avance de 0 a 1 entre dos segundos. */
const tramo = (t, desde, hasta) => Math.min(1, Math.max(0, (t - desde) / (hasta - desde)));
/** Entrada y salida suaves. */
const suave = (p) => (p < 0.5 ? 4 * p * p * p : 1 - (-2 * p + 2) ** 3 / 2);
/** Deslizamiento suave que se pasa un 5 % y vuelve. */
const swipe = (p) => (p < 0.75 ? 1.05 * suave(p / 0.75) : 1.05 - 0.05 * suave((p - 0.75) / 0.25));
const mezcla = (a, b, p) => a + (b - a) * p;
/** Ida y vuelta: 0 → 1 → 0. */
const pulso = (p) => Math.sin(Math.PI * p);

function mezclaColor(a, b, p) {
  const canal = (c, i) => parseInt(c.slice(1 + i * 2, 3 + i * 2), 16);
  return `rgb(${[0, 1, 2].map((i) => Math.round(mezcla(canal(a, i), canal(b, i), p))).join(",")})`;
}

// ===== Decorado =====
function Fondo({ color }) {
  return (
    <>
      <rect x="-60" y="-60" width="1700" height="840" fill={color} />
      {/* Rayos art déco: hacen visible el parallax */}
      {[120, 560, 1000, 1440].map((x) => (
        <g key={x} transform={`translate(${x} 560)`} fill="none" stroke={C.mostaza} strokeOpacity="0.22" strokeWidth="6">
          {[70, 120, 170].map((r) => <path key={r} d={`M${-r} 0A${r} ${r} 0 0 1 ${r} 0`} />)}
          <path d="M0 0V-210M0 0-120-170M0 0 120-170" />
        </g>
      ))}
      <rect x="-60" y="560" width="1700" height="220" fill={C.mostaza} />
      <rect x="-60" y="560" width="1700" height="10" fill={C.crema} />
    </>
  );
}

/** Edificio esquinero art déco en azul verdoso y crema. */
function Edificio() {
  const pisos = [0, 1, 2, 3, 4];
  return (
    <g>
      <rect x="125" y="0" width="50" height="40" rx="6" fill={C.beige} />
      <rect x="144" y="-34" width="12" height="38" rx="4" fill="#2F6B6A" />
      <path d="M75 40H225V470H75Z" fill="#5C9A96" />
      <path d="M0 110Q0 90 20 90H75V470H0Z" fill="#3F7C7A" />
      <path d="M225 90H280Q300 90 300 110V470H225Z" fill="#3F7C7A" />
      <rect x="132" y="40" width="36" height="430" fill={C.beige} />
      {pisos.map((i) => (
        <g key={i} transform={`translate(0 ${115 + i * 66})`}>
          <rect x="18" y="0" width="34" height="38" rx="4" fill={C.beige} />
          <rect x="248" y="0" width="34" height="38" rx="4" fill={C.beige} />
          <rect x="85" y="-4" width="38" height="30" fill="#2F6B6A" />
          <rect x="177" y="-4" width="38" height="30" fill="#2F6B6A" />
          <path d="M70 26H132Q132 48 101 48T70 26ZM168 26H230Q230 48 199 48T168 26Z" fill={C.beige} />
        </g>
      ))}
      <rect x="-12" y="442" width="324" height="18" rx="9" fill={C.beige} />
      <path d="M122 470V438Q150 412 178 438V470Z" fill="#2F6B6A" />
    </g>
  );
}

const TITULO = ["ZONA DE RIESGO", "DE SEDIMENTACIÓN"];

/** Cada letra se desliza desde la izquierda dentro de su máscara. */
function Titulo({ t }) {
  let n = 0;
  return (
    <h2 className="sed-titulo" aria-label={TITULO.join(" ")}>
      {TITULO.map((linea) => (
        <span key={linea} className="sed-linea" aria-hidden="true">
          {[...linea].map((letra, i) => {
            const p = suave(tramo(t, 4.95 + n * 0.022, 5.2 + n * 0.022));
            n += 1;
            return (
              <span key={i} className="sed-mascara">
                <span style={{ transform: `translateX(${(p - 1) * 105}%)` }}>{letra === " " ? " " : letra}</span>
              </span>
            );
          })}
        </span>
      ))}
    </h2>
  );
}

const OPCIONES = ["Sí", "No", "Soy un niño"];

function Botones({ t, respuesta, onElegir }) {
  const entrada = (i) => {
    const p = tramo(t, 5.7 + i * 0.1, 6.15 + i * 0.1);
    return { transform: `translateY(${(1 - swipe(p)) * 190}px)`, opacity: p > 0 ? 1 : 0 };
  };
  return (
    <div className="sed-botones">
      <span className="sed-pildora sed-pregunta" style={entrada(0)}>¿Estás con niños?</span>
      {OPCIONES.map((opcion, i) => (
        <button
          key={opcion}
          type="button"
          className={`sed-pildora ${i === 2 ? "sed-rosada" : "sed-vino"}`}
          style={entrada(i + 1)}
          aria-pressed={respuesta === opcion}
          onClick={() => onElegir(opcion)}
        >
          {opcion}
        </button>
      ))}
    </div>
  );
}

export function SecuenciaSedimentacion({ onResponder, onClose }) {
  const [t, setT] = useState(0);
  const [andando, setAndando] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [respuesta, setRespuesta] = useState(null);
  const reloj = useRef(0);

  // Con "menos movimiento" se muestra directamente la pantalla final.
  useEffect(() => {
    if (!andando && reloj.current === 0) {
      reloj.current = DURACION;
      setT(DURACION);
    }
  }, []);

  useEffect(() => {
    if (!andando) return undefined;
    let cuadro;
    let antes = performance.now();
    const avanzar = (ahora) => {
      reloj.current = Math.min(DURACION, reloj.current + Math.max(0, Math.min(ahora - antes, 100)) / 1000);
      antes = ahora;
      setT(Math.floor(reloj.current * FPS) / FPS);
      if (reloj.current >= DURACION) {
        setT(DURACION);
        setAndando(false);
      } else cuadro = requestAnimationFrame(avanzar);
    };
    cuadro = requestAnimationFrame(avanzar);
    return () => cancelAnimationFrame(cuadro);
  }, [andando]);

  function irA(segundo) {
    reloj.current = segundo;
    setT(segundo);
  }

  function alternar() {
    if (!andando && reloj.current >= DURACION) irA(0);
    setAndando(!andando);
  }

  // ===== Estado de cada elemento en el segundo t =====
  const lateral = tramo(t, 1.2, 1.5); // 1→2
  const zoom = swipe(tramo(t, 2.4, 3.2)); // 2→3
  const subida = tramo(t, 4.2, 5.0); // 3→4
  const sube = swipe(subida);
  const desenfoque = 5 * suave(tramo(t, 2.4, 3.2)) * (1 - suave(subida));

  // Panel: entra por la derecha; en 3→4 baja y vuelve a entrar desde abajo.
  const panelX = mezcla(1300, 150, swipe(lateral));
  const panelY = subida < 0.4 ? mezcla(70, 760, suave(subida / 0.4)) : mezcla(760, 40, swipe((subida - 0.4) / 0.6));
  const recorrido = 1150 * swipe(lateral); // parallax: fondo 30 %, edificio 60 %
  const parallaxFondo = -0.3 * recorrido * 0.5;
  const parallaxEdificio = -0.6 * recorrido * 0.12;

  // Tarjeta: respira y sale hacia la izquierda con desenfoque horizontal.
  const respiro = 1 + 0.005 * (1 - Math.cos(t * 5));
  const tarjetaX = -760 * suave(lateral);
  const barrido = 22 * pulso(lateral);

  // Círculo del ave.
  const llegada = tramo(t, 1.55, 2.05);
  let cy = mezcla(-170, 235, swipe(llegada));
  cy = mezcla(cy, 360, zoom);
  cy = mezcla(cy, 195, sube);
  const r = mezcla(mezcla(130, 270, zoom), 125, sube);
  const relleno = mezclaColor(C.pálido, C.vinotinto, suave(subida));

  const ave = {
    parpadeo: pulso(tramo(t, 2.08, 2.28)),
    giro: -5 * (1 - suave(tramo(t, 2.15, 2.4))),
    mirada: 3.5 * (1 - suave(tramo(t, 3.2, 3.55))),
    pico: pulso(tramo(t, 3.65, 4.05)),
    plumas: 5 * Math.sin(t * 7) * (t > 3.1 && t < 4.4 ? 1 : 0.3),
    asentir: 9 * pulso(tramo(t, 6.45, 6.9)),
  };

  return (
    <div className="sed">
      <div className="sed-lienzo">
        <svg viewBox="0 0 1280 720" role="group" aria-label="Aviso animado: zona de riesgo de sedimentación">
          <defs>
            <filter id="sed-barrido" x="-20%" width="140%">
              <feGaussianBlur stdDeviation={`${barrido} 0`} />
            </filter>
          </defs>

          <g style={{ filter: desenfoque > 0.1 ? `blur(${desenfoque}px)` : undefined }}>
            <g transform={`translate(${parallaxFondo} 0)`}>
              <Fondo color={mezclaColor(C.vinotinto, C.cafe, suave(subida))} />
            </g>
            <g transform={`translate(${890 + parallaxEdificio} ${150 + 2 * Math.sin(t * 4)})`}>
              <Edificio />
            </g>
            {/* Logo y campo de texto: se van con el primer deslizamiento */}
            <g transform={`translate(${parallaxFondo} 0)`} opacity={1 - suave(lateral)}>
              <rect x="40" y="32" width="290" height="76" rx="38" fill={C.crema} />
              <image href="/assets/images/logo.png" x="62" y="40" width="246" height="60" />
              <rect x="350" y="46" width="330" height="48" rx="24" fill={C.mostaza} />
              <rect x="376" y="66" width="150" height="8" rx="4" fill={C.crema} />
            </g>
            {t < 1.55 && (
              <g filter={barrido > 0.5 ? "url(#sed-barrido)" : undefined} transform={`translate(${tarjetaX} 0)`}>
                <g transform={`translate(330 340) scale(${respiro}) translate(-330 -340)`}>
                  <rect x="80" y="184" width="500" height="330" rx="44" fill="#000" opacity="0.18" />
                  <rect x="80" y="170" width="500" height="330" rx="44" fill={C.crema} />
                </g>
              </g>
            )}
            {t > 1.2 && (
              <g transform={`translate(${panelX} ${panelY})`}>
                <rect y="14" width="980" height="640" rx="48" fill="#000" opacity="0.18" />
                <rect width="980" height="640" rx="48" fill={C.mostaza} stroke={C.crema} strokeWidth="6" />
              </g>
            )}
          </g>

          {llegada > 0 && (
            <g transform={`translate(640 ${cy}) scale(${r / 100})`}>
              <clipPath id="sed-circulo"><circle r="100" /></clipPath>
              <circle cy="5" r="104" fill="#000" opacity="0.18" />
              <circle r="100" fill={relleno} />
              <g clipPath="url(#sed-circulo)">
                <g transform="translate(0 -4) scale(0.94)"><AveTeru {...ave} /></g>
              </g>
              <circle r="100" fill="none" stroke={mezclaColor(C.vinotinto, C.crema, suave(subida))} strokeWidth="6" />
            </g>
          )}

          {t >= 4.9 && (
            <foreignObject x="170" y="335" width="940" height="360">
              <Titulo t={t} />
              <Botones t={t} respuesta={respuesta} onElegir={(o) => { setRespuesta(o); onResponder?.(o); }} />
            </foreignObject>
          )}
        </svg>
      </div>

      <div className="sed-controles">
        <button type="button" onClick={alternar}>
          {andando ? "Pausa" : t >= DURACION ? "Repetir" : "Continuar"}
        </button>
        <input
          type="range"
          min="0"
          max={DURACION}
          step="0.05"
          value={t}
          aria-label="Posición de la animación en segundos"
          onChange={(e) => { setAndando(false); irA(Number(e.target.value)); }}
        />
        <span>{t.toFixed(1)} s</span>
        {onClose && <button type="button" onClick={onClose}>Cerrar</button>}
      </div>
    </div>
  );
}
