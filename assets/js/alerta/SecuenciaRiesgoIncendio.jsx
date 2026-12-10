// Storyboard "Riesgo de incendio" (unos 22 s, avance automático con pausa).
import { useEffect, useRef, useState } from "react";
import {
  AnimatePresence, motion, useAnimationFrame, useMotionValue, useMotionValueEvent, useReducedMotion, useTransform,
} from "framer-motion";
import { playSound, setSoundMuted } from "../components/sounds/react-bits-sound.js";
import check from "../components/sounds/check.js";
import { retumbo, pitidos } from "./sonidos.js";
import { crearAudio, pop } from "./audioIncendio.js";
import teru from "../../images/teru-incendio.png";
import { FolletoPlan } from "./FolletoPlan.jsx";

// Paleta de la serie "Datos & Territorios".
const C = { granate: "#7A1F1F", ocre: "#C8962B", amarillo: "#FBE38E", arena: "#D9B860", alerta: "#C62828" };

const DURACION = 22;
// Segundo en que empieza cada escena.
const INICIOS = [0, 4, 7, 11, 15, 19];
const TITULOS = ["Contexto", "Alguien avisa", "¡Alerta!", "Emergencia", "Zona de riesgo", "Plan de prevención"];

export function SecuenciaRiesgoIncendio({ barrio, onClose, onVerPlan }) {
  const [iniciada, setIniciada] = useState(false);
  const [pausada, setPausada] = useState(false);
  const [silencio, setSilencio] = useState(false);
  const [escena, setEscena] = useState(1);
  const [terminada, setTerminada] = useState(false);
  const tiempo = useMotionValue(0);
  const audio = useRef(null);
  const sinMovimiento = useReducedMotion();
  const andando = iniciada && !pausada && !terminada;

  useAnimationFrame((_, delta) => {
    if (!andando) return;
    tiempo.set(Math.min(DURACION, tiempo.get() + Math.min(delta, 100) / 1000));
  });

  useMotionValueEvent(tiempo, "change", (t) => {
    setEscena(INICIOS.filter((inicio) => t >= inicio).length);
    if (t >= DURACION) setTerminada(true);
  });

  // Paneo de cámara durante la escena 1.
  const paneoX = useTransform(tiempo, [0, 4], sinMovimiento ? ["0%", "0%"] : ["0%", "-8%"]);
  const paneoEscala = useTransform(tiempo, [0, 4], sinMovimiento ? [1, 1] : [1, 1.05]);
  const avance = useTransform(tiempo, [0, DURACION], [0, 1]);

  // ===== Sonido de cada escena =====
  useEffect(() => {
    const a = audio.current;
    if (!iniciada || !a) return;
    a.ambiente(escena === 1 ? 0.35 : escena === 6 ? 0.05 : 0.15);
    a.sirena(escena >= 3 && escena <= 5);
    const efecto = { 2: pop, 4: retumbo, 5: pitidos, 6: check }[escena];
    if (efecto) playSound(efecto).catch(() => {});
  }, [escena, iniciada]);

  useEffect(() => {
    if (pausada) audio.current?.pausar();
    else audio.current?.reanudar();
  }, [pausada]);

  useEffect(() => {
    audio.current?.silenciar(silencio);
    setSoundMuted(silencio);
  }, [silencio, iniciada]);

  useEffect(() => {
    // Si la pestaña se oculta, se pausa para que la sirena no siga sonando.
    const alOcultar = () => document.hidden && setPausada(true);
    document.addEventListener("visibilitychange", alOcultar);
    return () => {
      document.removeEventListener("visibilitychange", alOcultar);
      audio.current?.cerrar();
      audio.current = null;
      setSoundMuted(false);
    };
  }, []);

  function iniciar() {
    // El AudioContext solo puede arrancar desde un clic.
    audio.current ??= crearAudio();
    audio.current.reanudar();
    setIniciada(true);
  }

  function repetir() {
    tiempo.set(0);
    setEscena(1);
    setTerminada(false);
    setPausada(false);
  }

  const enEmergencia = escena === 4 && andando && !sinMovimiento;

  return (
    <div className="relative h-full w-full overflow-hidden font-deco uppercase" style={{ background: C.granate, color: C.granate }}>
      {/* ===== Escena 1: tarjeta y edificio con paneo (se desenfoca desde la escena 2) ===== */}
      <motion.div
        className="absolute inset-0"
        animate={{ filter: escena >= 2 ? "blur(4px)" : "blur(0px)" }}
        transition={{ duration: 0.8 }}
      >
        <div className="absolute inset-x-0 bottom-0 h-1/4" style={{ background: C.arena }} />
        <motion.div
          className="relative flex h-full flex-col items-center justify-end gap-4 px-[10%] pb-20 pt-32 md:flex-row md:justify-center md:gap-12 md:pb-16"
          style={{ x: paneoX, scale: paneoEscala }}
        >
          <div className="w-full rounded-3xl p-6 shadow-[0_12px_0_rgba(0,0,0,0.18)] md:w-1/2 md:p-10" style={{ background: C.amarillo }}>
            <p className="font-texto text-sm font-bold tracking-widest md:text-base">{barrio ?? "Tu zona"}</p>
            <h2 className="mt-2 text-3xl leading-tight md:text-6xl">Daño y vulnerabilidad</h2>
            <p className="mt-4 font-texto text-base normal-case md:text-xl">
              El calor, el viento y la vegetación seca hacen que el fuego avance rápido.
            </p>
          </div>
          <Edificio />
        </motion.div>
      </motion.div>

      {/* ===== Escena 2 en adelante: panel ocre que barre desde abajo ===== */}
      <AnimatePresence>
        {escena >= 2 && (
          <motion.div
            key="panel"
            className="absolute inset-x-3 bottom-10 top-32 rounded-[2.5rem] md:inset-x-16"
            style={{ background: C.ocre }}
            initial={{ y: "110%" }}
            animate={{ y: 0 }}
            exit={{ y: "110%" }}
            transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
          />
        )}
      </AnimatePresence>

      {/* Destello rojo de emergencia (menos de 3 por segundo). */}
      {escena === 4 && (
        <motion.div
          className="absolute inset-0"
          style={{ background: C.alerta }}
          animate={enEmergencia ? { opacity: [0.15, 0.85, 0.15] } : { opacity: 0.6 }}
          transition={enEmergencia ? { duration: 0.7, repeat: Infinity } : undefined}
        />
      )}

      {(escena === 3 || escena === 4) && <Llamas animar={andando && !sinMovimiento} />}

      {/* ===== El ave: pequeña arriba (escena 2), grande al centro (3 y 4) ===== */}
      {escena >= 2 && escena <= 5 && (
        <div className="pointer-events-none absolute inset-0">
          <motion.div
            className="absolute left-1/2"
            style={{ x: "-50%", y: "-50%" }}
            initial={{ top: "26%" }}
            animate={{ top: escena === 2 ? "26%" : escena === 5 ? "38%" : "48%" }}
            transition={{ type: "spring", stiffness: 120, damping: 16 }}
          >
            <motion.div
              initial={{ scale: 0 }}
              animate={{ scale: escena === 2 ? 0.5 : escena === 5 ? 0.8 : 1 }}
              transition={{ type: "spring", stiffness: 260, damping: 12 }}
            >
              <motion.div
                className="relative aspect-square w-[min(72vw,52vh)] overflow-hidden rounded-full border-[10px]"
                style={{ background: C.amarillo, borderColor: C.granate }}
                animate={enEmergencia ? { x: [0, -9, 8, -7, 9, 0], rotate: [0, -3, 3, -2, 2, 0] } : { x: 0, rotate: 0 }}
                transition={enEmergencia ? { duration: 0.35, repeat: Infinity } : { duration: 0.2 }}
              >
                {/* El dibujo está cortado a la izquierda y abajo: se agranda para esconder los cortes. */}
                <img src={teru} alt="Ave mascota dando la alerta" className="absolute left-[-10%] top-[4%] w-[115%] max-w-none" />
              </motion.div>
            </motion.div>
          </motion.div>
        </div>
      )}

      {/* ===== Textos de las escenas 3, 4 y 5 ===== */}
      <div aria-live="assertive" className="pointer-events-none absolute inset-x-6 bottom-20 flex flex-col items-center text-center">
        {escena === 3 && <Rotulo key="3" fondo={C.amarillo} color={C.granate}>¡Alerta de incendio!</Rotulo>}
        {escena === 4 && <Rotulo key="4" fondo={C.alerta} color={C.amarillo}>¡Emergencia!</Rotulo>}
        {escena === 5 && (
          <>
            <Rotulo key="5" fondo={C.granate} color={C.amarillo}>Zona en riesgo de incendio</Rotulo>
            <p className="mt-3 rounded-full px-4 py-1 font-texto text-base font-bold normal-case md:text-xl" style={{ background: C.amarillo }}>
              {barrio ? `${barrio}: ` : ""}en emergencia llama al 123
            </p>
          </>
        )}
      </div>

      {/* ===== Escena 6: espacio reservado para el plan ===== */}
      {escena === 6 && (
        <div className="absolute inset-0 flex items-center justify-center px-6">
          <motion.div initial={{ y: "100vh" }} animate={{ y: 0 }} transition={{ type: "spring", stiffness: 90, damping: 15 }}>
            <motion.button
              type="button"
              onClick={() => onVerPlan?.()}
              aria-label="Plan de prevención"
              className="flex h-[62vh] w-[82vw] cursor-pointer items-center justify-center rounded-3xl border-[8px] p-3 md:w-[420px]"
              style={{ background: C.amarillo, borderColor: C.granate }}
              animate={sinMovimiento ? { scale: 1 } : { scale: [1, 1.03, 1] }}
              transition={{ duration: 1.6, repeat: Infinity, ease: "easeInOut" }}
            >
              <FolletoPlan />
            </motion.button>
          </motion.div>
        </div>
      )}

      {/* ===== Cabecera fija: logo y barra de título ===== */}
      <header className="absolute left-4 right-4 top-4 flex flex-col items-start gap-2">
        <div className="rounded-full px-4 py-2" style={{ background: C.amarillo }}>
          <img src="/assets/images/logo.png" alt="Datos & Territorios" className="w-28 md:w-44" />
        </div>
        <p className="rounded-full px-4 py-1 text-sm tracking-widest md:text-lg" style={{ background: C.ocre }}>
          Riesgo de incendio · {TITULOS[escena - 1]}
        </p>
      </header>

      {/* ===== Controles ===== */}
      <div className="absolute right-4 top-4 flex gap-2">
        {iniciada && !terminada && (
          <Control onClick={() => setPausada(!pausada)} etiqueta={pausada ? "Continuar" : "Pausar"}>
            {pausada ? "▶" : "⏸"}
          </Control>
        )}
        {terminada && <Control onClick={repetir} etiqueta="Repetir">↻</Control>}
        {onClose && <Control onClick={onClose} etiqueta="Cerrar">✕</Control>}
        <Control onClick={() => setSilencio(!silencio)} etiqueta={silencio ? "Activar sonido" : "Silenciar"}>
          {silencio ? "🔇" : "🔊"}
        </Control>
      </div>

      <div className="absolute inset-x-4 bottom-4 z-10 h-2 overflow-hidden rounded-full" style={{ background: C.amarillo }} aria-hidden="true">
        <motion.div className="h-full origin-left" style={{ background: C.alerta, scaleX: avance }} />
      </div>

      {!iniciada && (
        <div className="absolute inset-0 flex items-center justify-center" style={{ background: "rgba(122, 31, 31, 0.75)" }}>
          <button
            type="button"
            onClick={iniciar}
            className="cursor-pointer rounded-full border-4 px-8 py-4 text-2xl uppercase tracking-widest md:text-3xl"
            style={{ background: C.amarillo, borderColor: C.ocre }}
          >
            ▶ Iniciar secuencia
          </button>
          {onClose && (
            <div className="absolute right-4 top-4">
              <Control onClick={onClose} etiqueta="Cerrar">✕</Control>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function Control({ onClick, etiqueta, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={etiqueta}
      title={etiqueta}
      className="flex size-11 cursor-pointer items-center justify-center rounded-full border-2 font-texto text-lg"
      style={{ background: C.amarillo, borderColor: C.granate, color: C.granate }}
    >
      {children}
    </button>
  );
}

function Rotulo({ fondo, color, children }) {
  return (
    <motion.p
      className="rounded-2xl px-6 py-3 text-3xl leading-tight md:text-6xl"
      style={{ background: fondo, color }}
      initial={{ y: 40, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
    >
      {children}
    </motion.p>
  );
}

// Llamas planas que suben desde abajo.
function Llamas({ animar }) {
  return (
    <div className="absolute inset-x-0 bottom-0 flex h-2/5 items-end justify-between" aria-hidden="true">
      {[0.7, 1, 0.6, 0.9, 0.75, 1, 0.65].map((alto, i) => (
        <motion.svg
          key={i}
          viewBox="0 0 60 100"
          preserveAspectRatio="none"
          className="w-[16%] origin-bottom"
          style={{ height: `${alto * 100}%` }}
          initial={{ y: "100%" }}
          animate={{ y: 0, scaleY: animar ? [1, 1.15, 0.92, 1] : 1 }}
          transition={{ y: { duration: 0.6 }, scaleY: { duration: 0.5 + (i % 3) * 0.15, repeat: animar ? Infinity : 0 } }}
        >
          <path d="M30 0C38 28 60 40 60 68a30 32 0 0 1-60 0C0 48 14 40 18 22c8 8 10 16 10 22 8-10 8-28 2-44Z" fill={C.alerta} />
          <path d="M31 42c6 16 17 22 17 37a18 20 0 0 1-36 0c0-12 9-16 11-26 4 5 5 9 5 13 4-6 5-15 3-24Z" fill={C.amarillo} />
        </motion.svg>
      ))}
    </div>
  );
}

// Edificio art déco: fachada escalonada con balcones curvos.
export function Edificio() {
  const azul = "#8FA3AD";
  const azulOscuro = "#5F7481";
  const crema = "#F3E7C6";
  return (
    <svg viewBox="0 0 220 320" className="h-[32vh] shrink-0 md:h-[68vh]" aria-hidden="true">
      <path d="M85 40V14h50v26Z" fill={crema} />
      <rect x="106" y="0" width="8" height="16" rx="3" fill={azulOscuro} />
      <path d="M50 320V62q0-22 22-22h76q22 0 22 22v258Z" fill={azul} />
      <path d="M15 320V112q0-14 14-14h26v222ZM165 320V98h26q14 0 14 14v208Z" fill={azulOscuro} />
      <rect x="95" y="40" width="30" height="240" fill={crema} />
      {[72, 120, 168, 216].map((y) => (
        <g key={y}>
          <path d={`M58 ${y}h28v22H58ZM134 ${y}h28v22h-28ZM101 ${y}h18v22h-18Z`} fill={azulOscuro} />
          <path d={`M44 ${y + 24}h50q0 16-25 16T44 ${y + 24}ZM126 ${y + 24}h50q0 16-25 16t-25-16Z`} fill={crema} />
          <path d={`M26 ${y + 40}h18v22H26ZM176 ${y + 40}h18v22h-18Z`} fill={crema} />
        </g>
      ))}
      <rect x="8" y="270" width="204" height="12" rx="6" fill={crema} />
      <path d="M90 320v-22q20-20 40 0v22Z" fill={crema} />
    </svg>
  );
}
