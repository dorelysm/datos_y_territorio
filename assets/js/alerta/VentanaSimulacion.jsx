// Ventana que se abre encima de la app: bloquea el fondo, cierra con Escape y devuelve el foco.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import "./alerta.css";

export function VentanaSimulacion({ etiqueta, onClose, children }) {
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
      aria-label={etiqueta}
      tabIndex={-1}
      className="simulacion fixed inset-0 z-50 overflow-y-auto overflow-x-hidden outline-none"
    >
      {children}
    </div>,
    document.body,
  );
}
