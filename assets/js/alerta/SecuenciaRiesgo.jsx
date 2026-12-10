// Secuencia de scrollytelling común a todos los riesgos: GSAP mueve la cámara
// con el scroll, Framer Motion hace el temblor y el pulso.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { motion, useReducedMotion } from "framer-motion";
import StrokeText from "../components/StrokeText.jsx";
import { useSound } from "../components/sounds/react-bits-sound.js";
import { sirena, retumbo, pitidos, check } from "./sonidos.js";

gsap.registerPlugin(ScrollTrigger);

// StrokeText pinta con atributos SVG: necesita el valor de --vinotinto, no la variable.
const VINO = "#782722";

// Dónde empieza cada fase, en % del recorrido.
const INICIOS = [0, 20, 50, 70, 85];
const faseDe = (porcentaje) => INICIOS.filter((inicio) => porcentaje >= inicio).length;

/**
 * riesgo         texto que completa "riesgo de ..."
 * imagen         { src, alt, clase }: ícono central; "clase" lo acomoda dentro del círculo
 * nota           texto de la nota de campo
 * barrio         opcional, se muestra junto a la alerta
 * scroller       elemento que hace scroll; si no se pasa, es la ventana
 * sonidoInicial  true cuando la secuencia se abre con un clic
 */
export function SecuenciaRiesgo({ riesgo, imagen, nota, barrio, scroller, sonidoInicial = false, onVerPlan }) {
  const recorrido = useRef(null);
  const camara = useRef(null);
  const [fase, setFase] = useState(1);
  const [conSonido, setConSonido] = useState(sonidoInicial);
  const sinMovimiento = useReducedMotion();

  useLayoutEffect(() => {
    const ctx = gsap.context(() => {
      const tl = gsap.timeline({
        defaults: { ease: "power2.inOut" },
        scrollTrigger: {
          trigger: recorrido.current,
          scroller: scroller ?? window,
          start: "top top",
          end: "bottom bottom",
          scrub: 1.5,
        },
        // Se lee de la línea de tiempo (no del scroll) para ir a la par de lo que se ve.
        onUpdate: () => setFase(faseDe(tl.progress() * 100)),
      });

      // La línea de tiempo dura 100: cada posición es un % del scroll.
      // El origen (75% 50%) es el centro de la segunda escena, así el zoom no se desvía.
      gsap.set(camara.current, { transformOrigin: "75% 50%" });

      tl
        // Fase 2: paneo y zoom suave
        .to(camara.current, { xPercent: -50, scale: 1.5, duration: 30 }, 20)
        // Fase 3: zoom extremo
        .to(camara.current, { scale: 3, duration: 20 }, 50)
        // Fase 4: destello y pantalla de zona de riesgo
        .fromTo(".destello", { autoAlpha: 0 }, { autoAlpha: 1, duration: 2 }, 69)
        .fromTo(".zona", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.5 }, 71)
        .to(".destello", { autoAlpha: 0, duration: 3 }, 71.5)
        .fromTo(".zona-circulo", { scale: 0.3 }, { scale: 1, duration: 6 }, 71)
        .fromTo(".zona-titulo", { y: 60, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 4 }, 74)
        .fromTo(".zona-nota", { x: 120, autoAlpha: 0, rotation: 10 }, { x: 0, autoAlpha: 1, rotation: 3, duration: 5 }, 76)
        // Fase 5: sube el plan de prevención
        .fromTo(".plan", { y: () => window.innerHeight, autoAlpha: 0 }, { y: 0, autoAlpha: 1, duration: 10 }, 85)
        // Pausa final con todo en pantalla
        .to({}, { duration: 5 }, 95);
    }, recorrido);

    return () => ctx.revert();
  }, [scroller]);

  // ===== Sonido: cada fase dispara el suyo, solo al avanzar =====
  const sonarSirena = useSound(sirena);
  const sonarRetumbo = useSound(retumbo);
  const sonarPitidos = useSound(pitidos);
  const sonarCheck = useSound(check);
  const faseAnterior = useRef(1);

  useEffect(() => {
    const avanza = fase > faseAnterior.current;
    faseAnterior.current = fase;
    if (!avanza || !conSonido) return;
    ({ 2: sonarSirena, 3: sonarRetumbo, 4: sonarPitidos, 5: sonarCheck })[fase]?.();
  }, [fase, conSonido, sonarSirena, sonarRetumbo, sonarPitidos, sonarCheck]);

  // El navegador solo deja sonar después de un clic; el scroll no cuenta.
  function alternarSonido() {
    if (!conSonido) sonarCheck();
    setConSonido(!conSonido);
  }

  const tiembla = fase === 3 && !sinMovimiento;

  return (
    <div ref={recorrido} className="simulacion relative h-[500vh] bg-mostaza font-deco uppercase text-vino">
      <div className="sticky top-0 h-screen w-full overflow-hidden">
        {/* ===== Cámara: dos escenas lado a lado ===== */}
        <div ref={camara} className="flex h-full w-[200%] will-change-transform">
          {/* Fase 1 */}
          <section className="relative flex h-full w-1/2 flex-col items-center justify-center gap-6 px-6 md:flex-row md:px-16">
            <div className="w-full md:w-3/5">
              <p className="mb-4 mt-8 inline-block max-w-[calc(100%-4.5rem)] md:mt-0 -rotate-2 bg-vino px-3 py-1 text-lg tracking-widest text-arena md:max-w-none md:text-2xl">
                Alerta: riesgo de {riesgo}
                {barrio && ` · ${barrio}`}
              </p>
              <h1 aria-label="Daño - Vulnerabilidad">
                {["DAÑO -", "VULNERABILIDAD"].map((linea) => (
                  <StrokeText
                    key={linea}
                    text={linea}
                    strokeColor={VINO}
                    fillColor={VINO}
                    strokeWidth={3}
                    trigger="scroll"
                    fontFamily="var(--fuente-deco)"
                    fontWeight={400}
                    letterSpacing={2}
                    className="[&>svg]:mx-0"
                  />
                ))}
              </h1>
              <p className="mt-6 font-texto text-base normal-case md:text-xl">Baja para ver la zona ↓</p>
            </div>
            <Edificio />
          </section>

          {/* Fases 2 y 3 */}
          <section className="relative flex h-full w-1/2 items-center justify-center">
            <div className="grano absolute inset-0" aria-hidden="true" />
            <motion.div
              className="relative flex aspect-square w-[min(60vw,55vh)] items-center justify-center overflow-hidden rounded-full border-[14px] border-vino bg-arena"
              animate={
                tiembla
                  ? { x: [0, -7, 8, -6, 5, -8, 0], y: [0, 5, -6, 7, -5, 3, 0], rotate: [0, -3, 3, -2, 2, -3, 0] }
                  : { x: 0, y: 0, rotate: 0 }
              }
              transition={tiembla ? { duration: 0.28, repeat: Infinity, ease: "linear" } : { duration: 0.15 }}
            >
              <img src={imagen.src} alt={imagen.alt} className={imagen.clase} />
            </motion.div>
          </section>
        </div>

        {/* Badge "2" */}
        <div className="absolute right-5 top-8 flex size-16 rotate-6 items-center justify-center rounded-full border-4 border-vino bg-arena text-4xl md:size-24 md:text-6xl">
          2
        </div>

        {/* ===== Fase 4 ===== */}
        <section className="zona invisible absolute inset-0 flex flex-col items-center justify-center gap-5 bg-mostaza px-6 md:flex-row md:gap-14">
          <div className="grano absolute inset-0" aria-hidden="true" />
          <div className="relative flex flex-col items-center gap-5">
            <div className="zona-circulo relative flex aspect-square w-[min(70vw,48vh)] items-center justify-center overflow-hidden rounded-full border-8 border-arena bg-vino">
              <img src={imagen.src} alt="" className={imagen.clase} />
            </div>
            <h2 className="zona-titulo max-w-2xl text-center text-4xl leading-none md:text-6xl">
              Zona de riesgo de {riesgo}
            </h2>
          </div>
          <aside className="zona-nota relative w-full max-w-xs border-2 border-dashed border-vino bg-arena p-5 font-texto normal-case shadow-[10px_10px_0_var(--vinotinto)]">
            <p className="mb-2 border-b-2 border-vino pb-1 text-sm uppercase tracking-widest">⚠ Nota de campo</p>
            <p className="text-lg leading-snug md:text-2xl">
              {nota}
            </p>
          </aside>
        </section>

        {/* ===== Fase 5 ===== */}
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <div className="plan pointer-events-auto invisible">
            <motion.button
              type="button"
              onClick={() => {
                if (conSonido) sonarCheck();
                onVerPlan?.();
              }}
              className="flex h-[80vh] w-[80vw] cursor-pointer items-center justify-center border-[8px] border-vino bg-arena p-8 text-center text-5xl uppercase leading-tight shadow-[16px_16px_0_var(--vinotinto)] focus-visible:outline-4 focus-visible:outline-offset-8 focus-visible:outline-vino md:h-[400px] md:w-[600px] md:text-7xl"
              animate={fase === 5 && !sinMovimiento ? { scale: [1, 1.035, 1] } : { scale: 1 }}
              transition={fase === 5 ? { duration: 1.6, repeat: Infinity, ease: "easeInOut" } : { duration: 0.2 }}
              whileHover={{ rotate: -1 }}
              whileTap={{ rotate: 0, x: 8, y: 8 }}
            >
              Espacio de plan de prevención
            </motion.button>
          </div>
        </div>

        <div className="destello pointer-events-none invisible absolute inset-0 bg-arena" aria-hidden="true" />

        <div className="cinta absolute inset-x-0 top-0 h-4" aria-hidden="true" />
        <div className="cinta absolute inset-x-0 bottom-0 h-4" aria-hidden="true" />

        <button
          type="button"
          onClick={alternarSonido}
          aria-pressed={conSonido}
          className="absolute bottom-8 left-5 cursor-pointer border-4 border-vino bg-arena px-4 py-2 text-base uppercase tracking-wider aria-pressed:bg-vino aria-pressed:text-arena"
        >
          {conSonido ? "Sonido activado" : "Activar sonido"}
        </button>
      </div>
    </div>
  );
}

// Edificio abstracto hecho con bloques.
function Edificio() {
  return (
    <div className="flex h-[34vh] w-full items-end justify-center md:h-[65vh] md:w-2/5" aria-hidden="true">
      <Torre pisos={4} className="h-[62%] w-1/4 -rotate-2 bg-arena" ventana="bg-vino" />
      <Torre pisos={7} className="relative z-10 h-full w-2/5 bg-vino" ventana="bg-arena" />
      <Torre pisos={3} className="h-[45%] w-1/4 rotate-3 bg-arena" ventana="bg-vino" />
    </div>
  );
}

function Torre({ pisos, className, ventana }) {
  return (
    <div className={`grid max-w-44 grid-cols-3 gap-2 border-4 border-vino p-3 ${className}`}>
      {Array.from({ length: pisos * 3 }, (_, i) => (
        // Algunas ventanas faltan: daño.
        <span key={i} className={i % 7 === 4 ? "" : ventana} />
      ))}
    </div>
  );
}
