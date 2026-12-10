// Simulación de riesgo de incendios. No es una página: se abre encima de la
// pantalla actual cuando el usuario busca un barrio y pulsa "Simulación".
//
//   <FireRiskSimulation isSimulationActive={activa} barrio={barrio} onClose={() => setActiva(false)} />
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import "./alerta.css";
import { SecuenciaRiesgoIncendio } from "./SecuenciaRiesgoIncendio.jsx";

export function FireRiskSimulation({ isSimulationActive, ...props }) {
  // Se desmonta al cerrar: la próxima simulación empieza desde cero.
  return isSimulationActive ? <Ventana {...props} /> : null;
}

function Ventana({ barrio, onClose, onVerPlan }) {
  const [contenedor, setContenedor] = useState(null);
  const cerrar = useRef(onClose);
  cerrar.current = onClose;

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
      className="simulacion fixed inset-0 z-50 overflow-hidden outline-none"
    >
      <SecuenciaRiesgoIncendio barrio={barrio} onClose={onClose} onVerPlan={onVerPlan} />
    </div>,
    document.body,
  );
}
