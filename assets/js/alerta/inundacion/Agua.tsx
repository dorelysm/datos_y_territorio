// Lluvia, agua con oleaje, burbujas y objetos flotantes.
// Las animaciones en bucle son CSS (inundacion.css) para poder pausarlas todas a la vez.
import { useMemo } from "react";
import { motion, useTransform, type MotionValue } from "framer-motion";
// @ts-ignore: componente en JavaScript
import { Edificio } from "../SecuenciaRiesgoIncendio.jsx";
import { COLORES } from "./datos.ts";

export function Lluvia({ gotas }: { gotas: number }) {
  const particulas = useMemo(
    () => Array.from({ length: gotas }, () => ({
      left: `${Math.random() * 120 - 10}%`,
      animationDelay: `${-Math.random()}s`,
      animationDuration: `${0.6 + Math.random() * 0.5}s`,
    })),
    [gotas],
  );
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      {particulas.map((estilo, i) => <span key={i} className="inu-gota" style={estilo} />)}
    </div>
  );
}

export function Burbujas({ cantidad = 18 }: { cantidad?: number }) {
  const burbujas = useMemo(
    () => Array.from({ length: cantidad }, () => {
      const lado = 6 + Math.random() * 14;
      return {
        left: `${Math.random() * 96}%`,
        width: lado,
        height: lado,
        animationDelay: `${-Math.random() * 4}s`,
        animationDuration: `${2.5 + Math.random() * 2.5}s`,
      };
    }),
    [cantidad],
  );
  return <>{burbujas.map((estilo, i) => <span key={i} className="inu-burbuja" style={estilo} />)}</>;
}

// Una ola: el dibujo se repite dos veces para que el bucle no tenga cortes.
const OLA = "M0 30 Q150 0 300 30 T600 30 T900 30 T1200 30 T1500 30 T1800 30 T2100 30 T2400 30 V60 H0Z";

function Ola({ clase, opacidad }: { clase: string; opacidad: number }) {
  return (
    <svg viewBox="0 0 2400 60" preserveAspectRatio="none" className={`absolute bottom-full left-0 h-[7cqh] w-[200%] ${clase}`}>
      <path d={OLA} fill={COLORES.agua} fillOpacity={opacidad} stroke={COLORES.espuma} strokeWidth="4" />
    </svg>
  );
}

function Flotantes() {
  return (
    <>
      {/* Hoja */}
      <svg viewBox="0 0 60 30" className="inu-flota absolute left-[12%] top-0 w-[8cqmin]">
        <path d="M2 15Q22-6 58 12 34 36 2 15Z" fill="#6E8B3D" />
        <path d="M4 15 50 13" stroke="#43571F" strokeWidth="2" />
      </svg>
      {/* Botella */}
      <svg viewBox="0 0 80 30" className="inu-flota absolute left-[46%] top-2 w-[11cqmin]" style={{ animationDelay: "-1.2s" }}>
        <path d="M4 5h42q8 0 12 6h10v8H58q-4 6-12 6H4Z" fill={COLORES.espuma} stroke="#fff" strokeWidth="2" />
        <rect x="68" y="10" width="8" height="10" rx="2" fill={COLORES.alerta} />
      </svg>
      {/* Chancleta */}
      <svg viewBox="0 0 70 34" className="inu-flota absolute left-[78%] top-0 w-[10cqmin]" style={{ animationDelay: "-2.1s" }}>
        <rect x="2" y="6" width="66" height="22" rx="11" fill={COLORES.mostaza} />
        <path d="M24 8 40 17 24 26M40 17h8" fill="none" stroke={COLORES.granate} strokeWidth="4" strokeLinecap="round" />
      </svg>
    </>
  );
}

interface AguaProps {
  /** Altura del agua, de 0 a 1. */
  nivel: MotionValue<number>;
  /** Muestra burbujas, objetos flotantes y el reflejo del edificio. */
  detalles?: boolean;
}

export function Agua({ nivel, detalles = false }: AguaProps) {
  const altura = useTransform(nivel, (n) => `${n * 100}%`);
  const visible = useTransform(nivel, (n) => (n > 0.005 ? 1 : 0));
  return (
    <motion.div
      className="pointer-events-none absolute inset-x-0 bottom-0"
      style={{ height: altura, opacity: visible }}
      aria-hidden="true"
    >
      <Ola clase="inu-ola-atras" opacidad={0.5} />
      <div className="absolute inset-0 overflow-hidden" style={{ background: "rgba(47, 111, 159, 0.75)" }}>
        {detalles && (
          <>
            <div className="inu-reflejo absolute right-[8%] top-0 opacity-30">
              <div className="-scale-y-100"><Edificio /></div>
            </div>
            <Burbujas />
          </>
        )}
        {[14, 38, 63].map((top, i) => (
          <span key={top} className="inu-brillo" style={{ top: `${top}%`, left: `${10 + i * 28}%` }} />
        ))}
      </div>
      <Ola clase="inu-ola-frente" opacidad={0.75} />
      {detalles && <Flotantes />}
    </motion.div>
  );
}
