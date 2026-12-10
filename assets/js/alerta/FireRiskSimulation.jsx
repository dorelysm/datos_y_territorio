// Simulación de riesgo de incendios. No es una página: se abre encima de la
// pantalla actual cuando el usuario busca un barrio y pulsa "Simulación".
//
//   <FireRiskSimulation isSimulationActive={activa} barrio={barrio} onClose={() => setActiva(false)} />
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import "./alerta.css";
import { SecuenciaRiesgo } from "./SecuenciaRiesgo.jsx";
import teru from "../../images/teru-incendio.png";

// El dibujo está cortado a la izquierda y abajo: se agranda para que
// esos cortes queden por fuera del círculo.
const IMAGEN = {
  src: teru,
  alt: "Ave en alerta por riesgo de incendios",
  clase: "absolute left-[-10%] top-[4%] w-[115%] max-w-none",
};

export function FireRiskSimulation({ isSimulationActive, ...props }) {
  // Se desmonta al cerrar: la próxima simulación empieza desde cero.
  return isSimulationActive ? <Ventana {...props} /> : null;
}

function Ventana({ barrio, onClose, onVerPlan }) {
  const [contenedor, setContenedor] = useState(null);
  const [fuenteLista, setFuenteLista] = useState(false);
  const cerrar = useRef(onClose);
  cerrar.current = onClose;

  // StrokeText mide las letras al montarse: la fuente tiene que estar cargada antes.
  useEffect(() => {
    const listo = () => setFuenteLista(true);
    document.fonts.load('128px "Artisual Deco"').then(listo, listo);
  }, []);

  useEffect(() => {
    if (!contenedor) return;
    const focoAnterior = document.activeElement;
    const desbordeAnterior = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // la página de atrás no se mueve
    const app = document.querySelector("app");
    if (app) app.inert = true; // ni recibe foco ni clics
    contenedor.focus();
    const alTeclear = (e) => e.key === "Escape" && cerrar.current?.();
    window.addEventListener("keydown", alTeclear);
    return () => {
      window.removeEventListener("keydown", alTeclear);
      document.body.style.overflow = desbordeAnterior;
      if (app) app.inert = false;
      // Se espera a que la pantalla de atrás vuelva a estar disponible.
      requestAnimationFrame(() => focoAnterior?.focus?.());
    };
  }, [contenedor]);

  return createPortal(
    <div
      ref={setContenedor}
      role="dialog"
      aria-modal="true"
      aria-label="Simulación de riesgo de incendios"
      tabIndex={-1}
      className="simulacion fixed inset-0 z-50 overflow-y-auto overflow-x-hidden bg-mostaza outline-none"
    >
      {contenedor && fuenteLista && (
        <SecuenciaRiesgo
          riesgo="incendios"
          imagen={IMAGEN}
          nota="Esto tiene que estar focalizado con los arroyos que están cerca"
          barrio={barrio}
          scroller={contenedor}
          sonidoInicial
          onVerPlan={onVerPlan}
        />
      )}
      <button
        type="button"
        onClick={onClose}
        className="fixed left-5 top-6 z-10 cursor-pointer border-4 border-vino bg-arena px-3 py-1 font-deco text-base uppercase tracking-wider text-vino"
      >
        ✕ Cerrar
      </button>
    </div>,
    document.body,
  );
}
