// Barra lateral del panel: se pliega en escritorio y es un cajón sobre el mapa en pantallas angostas.
import { useEffect, useRef, useState } from "react";

const CLAVE_PLEGADO = "panel-plegado";
const FOCALIZABLES = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

// Un elemento dentro de un <details> cerrado no se puede enfocar (salvo su propio <summary>).
function esAlcanzable(el) {
  if (el.offsetParent === null) return false;
  for (let d = el.closest("details:not([open])"); d; d = d.parentElement?.closest("details:not([open])")) {
    if (!(el.tagName === "SUMMARY" && el.parentElement === d)) return false;
  }
  return true;
}

// true cuando la pantalla es angosta (el panel pasa a ser un cajón).
export function useMovil() {
  const consulta = "(max-width: 899px)";
  const [movil, setMovil] = useState(() => window.matchMedia(consulta).matches);
  useEffect(() => {
    const lista = window.matchMedia(consulta);
    const alCambiar = () => setMovil(lista.matches);
    lista.addEventListener("change", alCambiar);
    return () => lista.removeEventListener("change", alCambiar);
  }, []);
  return movil;
}

// Estado de plegado guardado en localStorage (si el navegador lo bloquea, solo vale para esta visita).
export function usePlegado() {
  const [plegado, setPlegado] = useState(() => {
    try {
      return localStorage.getItem(CLAVE_PLEGADO) === "1";
    } catch {
      return false;
    }
  });
  function cambiar(valor) {
    setPlegado(valor);
    try {
      localStorage.setItem(CLAVE_PLEGADO, valor ? "1" : "0");
    } catch {
      // sin almacenamiento: no se recuerda
    }
  }
  return [plegado, cambiar];
}

export function SeccionPanel({ titulo, abierta = false, children }) {
  return (
    <details className="panel-seccion" open={abierta || undefined}>
      <summary>{titulo}</summary>
      <div className="panel-seccion-cuerpo">{children}</div>
    </details>
  );
}

// movil + abierto: cajón visible. Escape lo cierra; el foco entra al abrirlo (el que lo abrió lo recupera).
export function PanelLateral({ movil, abierto, onCerrar, plegado, onPlegar, children }) {
  const boton = useRef(null);

  useEffect(() => {
    if (!movil || !abierto) return undefined;
    boton.current?.focus();
    // Escape cierra; Tab da la vuelta dentro del cajón (el mapa está inerte, pero la barra superior no).
    const alTeclear = (e) => {
      if (e.key === "Escape") {
        onCerrar();
        return;
      }
      if (e.key !== "Tab") return;
      const aside = document.getElementById("panel-lateral");
      const foco = [...aside.querySelectorAll(FOCALIZABLES)].filter(esAlcanzable);
      if (!foco.length) return;
      const primero = foco[0];
      const ultimo = foco[foco.length - 1];
      const dentro = aside.contains(document.activeElement);
      if (e.shiftKey && (document.activeElement === primero || !dentro)) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && (document.activeElement === ultimo || !dentro)) {
        e.preventDefault();
        primero.focus();
      }
    };
    document.addEventListener("keydown", alTeclear);
    return () => document.removeEventListener("keydown", alTeclear);
  }, [movil, abierto, onCerrar]);

  const escondido = movil ? !abierto : false;
  const recogido = !movil && plegado;
  return (
    <aside id="panel-lateral" className="panel-lateral" aria-label="Capas y filtros"
      data-plegado={recogido} data-abierto={movil ? abierto : undefined} hidden={escondido}>
      {movil ? (
        <button ref={boton} type="button" className="panel-plegar" onClick={onCerrar}>Cerrar panel</button>
      ) : (
        <button type="button" className="panel-plegar" aria-expanded={!plegado} aria-controls="panel-cuerpo"
          onClick={() => onPlegar(!plegado)}>
          <span className="panel-plegar-icono" aria-hidden="true">{plegado ? "»" : "«"}</span>
          <span className={recogido ? "solo-lector" : undefined}>{plegado ? "Mostrar panel" : "Plegar panel"}</span>
        </button>
      )}
      <div id="panel-cuerpo" className="panel-cuerpo-lateral" hidden={recogido}>{children}</div>
      <div className="panel-pie" hidden={recogido} aria-hidden="true">
        <svg className="colinas" viewBox="0 0 1440 200" preserveAspectRatio="none">
          <path className="colina-mostaza" d="M0 90C180 10 360 40 540 100S900 170 1100 90s280-50 340-20v130H0Z" />
          <path className="colina-beige" d="M0 150c200-60 380-20 560 10s330 20 520-30 280-30 360 10v60H0Z" />
        </svg>
        <img className="panel-edificio" src="/assets/images/edificio-garcia.png" alt="" />
      </div>
    </aside>
  );
}
