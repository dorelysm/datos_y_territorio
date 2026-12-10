// Storyboard "Riesgo de inundación" por barrio (26 s, avance automático con pausa).
//
//   <SecuenciaInundacionBarrios planContent={<MiPlan />} />
import { useEffect, useState, type ReactNode } from "react";
import {
  AnimatePresence, motion, useAnimationFrame, useMotionValue, useMotionValueEvent, useReducedMotion, useTransform,
} from "framer-motion";
import "../alerta.css";
import "./inundacion.css";
import {
  AGUA_NIVELES, AGUA_SEGUNDOS, barrios, COLORES as C, DURACION_TOTAL, INICIOS, LINEA_DE_TIEMPO,
  type BarrioId, type Respuesta,
} from "./datos.ts";
import { useSonidos } from "./useSonidos.ts";
import { Agua, Lluvia } from "./Agua.tsx";
import { Escena1, Escena2, Escena3, Escena4, Escena5, Escena6, Teru } from "./Escenas.tsx";

const escenaEn = (segundo: number) => INICIOS.filter((inicio) => segundo >= inicio).length - 1;

interface Props {
  /** Contenido del cuadrado final. También se puede pasar como children. */
  planContent?: ReactNode;
  /** Reemplaza el texto pequeño del cuadrado final. */
  notaPlan?: string;
  children?: ReactNode;
  onClose?: () => void;
}

export function SecuenciaInundacionBarrios({ planContent, notaPlan, children, onClose }: Props) {
  const [barrioId, setBarrioId] = useState<BarrioId>("la-playa");
  const [iniciada, setIniciada] = useState(false);
  const [pausada, setPausada] = useState(false);
  const [silencio, setSilencio] = useState(false);
  const [indice, setIndice] = useState(0);
  const [terminada, setTerminada] = useState(false);
  const [respuesta, setRespuesta] = useState<Respuesta | null>(null);
  const sinMovimiento = useReducedMotion();
  const sonidos = useSonidos(silencio);
  const tiempo = useMotionValue(0);

  const barrio = barrios[barrioId];
  const escena = LINEA_DE_TIEMPO[indice];
  const numero = indice + 1;
  const andando = iniciada && !pausada && !terminada;

  // ===== Reloj =====
  useAnimationFrame((_, delta) => {
    if (!andando) return;
    const ahora = tiempo.get();
    const i = escenaEn(ahora);
    let siguiente = ahora + Math.min(delta, 100) / 1000;
    // La consulta ciudadana detiene el avance hasta que haya respuesta.
    if (LINEA_DE_TIEMPO[i].esperaInteraccion && !respuesta) {
      siguiente = Math.min(siguiente, INICIOS[i] + LINEA_DE_TIEMPO[i].duracion - 0.01);
    }
    tiempo.set(Math.min(DURACION_TOTAL, siguiente));
  });

  const nivelAgua = useTransform(tiempo, AGUA_SEGUNDOS, AGUA_NIVELES);
  useMotionValueEvent(nivelAgua, "change", (n) => sonidos.nivelAgua(n));

  useMotionValueEvent(tiempo, "change", (t) => {
    setIndice(escenaEn(t));
    setTerminada(t >= DURACION_TOTAL);
  });

  // Cámara: paneo en la escena 1.
  const paneoX = useTransform(tiempo, [0, 4], ["0%", sinMovimiento ? "0%" : "-8%"]);
  const paneoEscala = useTransform(tiempo, [0, 4], [1, sinMovimiento ? 1 : 1.05]);

  // ===== Sonido =====
  useEffect(() => {
    if (iniciada) sonidos.escena(escena.sonido);
  }, [escena, iniciada, sonidos]);

  useEffect(() => {
    sonidos.burbujas(andando && Boolean(escena.sonido.burbujas));
    return () => sonidos.burbujas(false);
  }, [escena, andando, sonidos]);

  useEffect(() => {
    if (iniciada) sonidos.pausar(pausada);
  }, [pausada, iniciada, sonidos]);

  useEffect(() => {
    const alOcultar = () => document.hidden && setPausada(true);
    document.addEventListener("visibilitychange", alOcultar);
    return () => document.removeEventListener("visibilitychange", alOcultar);
  }, []);

  // ===== Controles =====
  function iniciar() {
    sonidos.iniciar();
    sonidos.clic();
    setIniciada(true);
    setPausada(false);
  }

  function saltar(i: number) {
    if (!iniciada) iniciar();
    setPausada(false);
    setTerminada(false);
    tiempo.set(INICIOS[i] + 0.001);
    setIndice(i);
  }

  function reiniciar() {
    setRespuesta(null);
    saltar(0);
  }

  function responder(r: Respuesta) {
    sonidos.clic();
    setRespuesta(r);
    saltar(4);
  }

  const zoom = sinMovimiento ? 1.3 : 2.2;
  const teru = {
    2: { top: "30%", scale: 1 },
    3: { top: "50%", scale: zoom },
    4: { top: "33%", scale: 1 },
  }[numero];

  return (
    <div className="simulacion flex h-full min-h-dvh w-full flex-col items-center justify-center gap-3 p-3 pt-16 font-deco uppercase" style={{ background: C.granate, color: C.granate }}>
      <div className="fixed right-3 top-3 z-50 flex gap-2">
        {onClose && <Boton etiqueta="Cerrar" onClick={onClose}>✕</Boton>}
        <Boton etiqueta={silencio ? "Activar sonido" : "Silenciar"} onClick={() => setSilencio(!silencio)}>
          {silencio ? "🔇" : "🔊"}
        </Boton>
      </div>

      {/* ===== Lienzo ===== */}
      <div
        className="inu-lienzo relative overflow-hidden rounded-3xl border-4"
        style={{ background: C.granate, borderColor: C.mostaza }}
        data-pausado={!andando && iniciada}
      >
        <div className="absolute inset-x-0 bottom-0 h-1/4" style={{ background: C.arena }} />

        {/* Fondo: la escena 1 queda desenfocada detrás de las demás. */}
        <motion.div
          className="absolute inset-0"
          animate={{ filter: numero >= 2 ? "blur(4px)" : "blur(0px)", x: numero === 6 && !sinMovimiento ? "6%" : "0%" }}
          transition={{ duration: 1.2 }}
        >
          <motion.div className="h-full" style={{ x: paneoX, scale: paneoEscala }}>
            <Escena1 barrio={barrio.nombre} nota={barrio.nota} />
          </motion.div>
        </motion.div>

        {numero >= 2 && (
          <motion.div className="absolute inset-0" animate={{ x: numero === 6 && !sinMovimiento ? "2%" : "0%" }} transition={{ duration: 1.5 }}>
            <Escena2 />
          </motion.div>
        )}

        {numero <= 5 && <Lluvia gotas={numero === 1 ? 35 : 80} />}

        {/* Teru: aparece pequeño, la cámara se le acerca y luego queda en su círculo granate. */}
        <AnimatePresence>
          {teru && (
            <motion.div
              key="teru"
              // En la escena 4 va por encima del agua.
              className={`absolute left-1/2 ${numero === 4 ? "z-10" : ""}`}
              style={{ x: "-50%", y: "-50%" }}
              initial={{ top: teru.top, opacity: 0 }}
              animate={{ top: teru.top, opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ type: "spring", stiffness: 100, damping: 16 }}
            >
              <motion.div
                initial={{ scale: 0 }}
                animate={{ scale: teru.scale }}
                transition={numero === 3 ? { duration: 2.5, ease: "easeInOut" } : { type: "spring", stiffness: 260, damping: 12 }}
              >
                <div className={numero === 3 && !sinMovimiento ? "inu-temblor" : undefined}>
                  {numero === 4 ? <Teru fondo={C.granate} borde={C.amarillo} /> : <Teru />}
                </div>
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>

        <Agua nivel={nivelAgua} detalles={numero === 4 || numero === 5} />

        {numero === 3 && <Escena3 />}
        {numero === 4 && <Escena4 barrio={barrio.nombre} onResponder={responder} />}
        {numero === 5 && <Escena5 barrio={barrio.nombre} respuesta={respuesta} />}
        {numero === 6 && <Escena6 barrio={barrio.nombre} nota={notaPlan}>{planContent ?? children}</Escena6>}

        <div className="absolute left-[2cqw] top-[2cqh] z-20 rounded-full px-[2cqmin] py-[1cqmin]" style={{ background: C.amarillo }}>
          <img src="/assets/images/logo.png" alt="Datos & Territorios" className="w-[24cqmin]" />
        </div>

        {/* ===== Antes de empezar: elegir barrio ===== */}
        {!iniciada && (
          <div className="absolute inset-0 z-30 flex flex-col items-center justify-center gap-[3cqmin] p-4 text-center" style={{ background: "rgba(122, 31, 31, 0.93)", color: C.amarillo }}>
            <p className="text-2xl md:text-4xl">Elige tu barrio</p>
            <div role="radiogroup" aria-label="Barrio" className="flex flex-wrap justify-center gap-2">
              {(Object.keys(barrios) as BarrioId[]).map((id) => (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={id === barrioId}
                  onClick={() => setBarrioId(id)}
                  className="cursor-pointer rounded-full border-2 px-4 py-2 text-base uppercase tracking-wider md:text-xl"
                  style={{ borderColor: C.amarillo, background: id === barrioId ? C.amarillo : "transparent", color: id === barrioId ? C.granate : C.amarillo }}
                >
                  {barrios[id].nombre}
                </button>
              ))}
            </div>
            <button type="button" onClick={iniciar} className="cursor-pointer rounded-full border-4 px-8 py-3 text-2xl uppercase tracking-widest" style={{ background: C.amarillo, borderColor: C.mostaza, color: C.granate }}>
              ▶ Iniciar
            </button>
          </div>
        )}
      </div>

      {/* ===== Barra de controles ===== */}
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Boton etiqueta="Reiniciar" onClick={reiniciar}>⏮</Boton>
        <Boton etiqueta={pausada ? "Continuar" : "Pausa"} onClick={() => (iniciada ? setPausada(!pausada) : iniciar())}>⏯</Boton>
        <div className="flex gap-1">
          {LINEA_DE_TIEMPO.map((e, i) => (
            <button
              key={e.id}
              type="button"
              aria-label={`Ir a la escena ${i + 1}`}
              aria-current={i === indice ? "step" : undefined}
              onClick={() => saltar(i)}
              className="flex size-7 cursor-pointer items-center justify-center border-0 bg-transparent"
            >
              <span className="size-3.5 rounded-full border-2" style={{ borderColor: C.amarillo, background: i <= indice && iniciada ? C.amarillo : "transparent" }} />
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm" style={{ color: C.amarillo }}>
          Barrio
          <select
            value={barrioId}
            onChange={(e) => setBarrioId(e.target.value as BarrioId)}
            className="rounded-full px-3 py-2 font-texto"
            style={{ background: C.amarillo, color: C.granate }}
          >
            {(Object.keys(barrios) as BarrioId[]).map((id) => <option key={id} value={id}>{barrios[id].nombre}</option>)}
          </select>
        </label>
      </div>
    </div>
  );
}

function Boton({ etiqueta, onClick, children }: { etiqueta: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={etiqueta}
      title={etiqueta}
      className="flex size-11 cursor-pointer items-center justify-center rounded-full border-2 font-texto text-lg"
      style={{ background: C.amarillo, borderColor: C.mostaza, color: C.granate }}
    >
      {children}
    </button>
  );
}
