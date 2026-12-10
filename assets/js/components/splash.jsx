// Intro: primero el logo en grande con una baldosa rodando y después las baldosas cargando.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

const LOGO_MS = 1000;
const LOADING_MS = 3000;
const FADE_MS = 400;
const LOADING_TILES = 7;

export function Splash({ onFinish, onExit }) {
  const [phase, setPhase] = useState("logo");
  const logo = useRef(null);
  // Siempre se llama a la versión más reciente de las funciones recibidas.
  const callbacks = useRef({});
  callbacks.current = { onFinish, onExit };

  useEffect(() => {
    let cancelled = false;
    const timers = [];
    const later = (ms, action) => timers.push(setTimeout(action, ms));

    // El segundo del logo empieza a contar cuando la imagen ya se puede ver.
    logo.current.decode().catch(() => {}).then(() => {
      if (cancelled) return;
      later(LOGO_MS, () => setPhase("loading"));
      // La página aparece mientras la intro se desvanece.
      later(LOGO_MS + LOADING_MS, () => {
        setPhase("leaving");
        callbacks.current.onFinish();
      });
      later(LOGO_MS + LOADING_MS + FADE_MS, () => callbacks.current.onExit());
    });

    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
    };
  }, []);

  return createPortal(
    <div
      className={phase === "leaving" ? "intro saliendo" : "intro"}
      role="status"
      style={{ "--duracion-logo": `${LOGO_MS}ms`, "--duracion-carga": `${LOADING_MS}ms` }}
    >
      {phase === "logo" ? (
        <div className="intro-logo">
          <img ref={logo} src="/assets/images/logo.png" alt="Datos y Territorios" />
          <div className="pista" aria-hidden="true"><span className="rodante" /></div>
        </div>
      ) : (
        <div className="intro-carga">
          <div className="carga-baldosas" aria-hidden="true">
            {Array.from({ length: LOADING_TILES }, (_, i) => <span key={i} style={{ "--i": i }} />)}
          </div>
          <div className="carga-barra" aria-hidden="true"><span /></div>
          <p>CARGANDO</p>
        </div>
      )}
    </div>,
    document.body,
  );
}
