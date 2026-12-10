// Panel de analista y administrador: barra superior fina y, debajo, la barra lateral con el mapa.
// En la barra superior queda la vista actual (hoy solo el mapa) para sumar las demás vistas después.
import { useCallback, useEffect, useRef, useState } from "react";
import { MapaRiesgo } from "../components/mapaRiesgo.jsx";
import { PuertaAviso } from "../components/avisoPrivacidad.jsx";
import { useMovil } from "../components/panelLateral.jsx";

const ROLES = { administrador: "administrador", analista: "analista" };

export function AdminLayout({ user, onLogout, onUserChange }) {
  // Cajón de capas y filtros en pantallas angostas; al cerrarlo el foco vuelve al botón que lo abrió.
  const [cajon, setCajon] = useState(false);
  const boton = useRef(null);
  const estabaAbierto = useRef(false);
  const movil = useMovil();
  const cambiarCajon = useCallback((abierto) => setCajon(abierto), []);

  useEffect(() => {
    // Solo se devuelve el foco si el cajón se cerró en pantalla angosta (no al agrandar la ventana).
    if (estabaAbierto.current && !cajon && movil) boton.current?.focus();
    estabaAbierto.current = cajon;
  }, [cajon, movil]);

  return (
    <div className="tablero">
      <header className="barra">
        <h1 className="barra-marca">
          <img src="/assets/images/logo.png" alt="Datos y Territorios" />
        </h1>
        <nav className="barra-vistas" aria-label="Vistas del panel">
          <ul>
            <li><span aria-current="page">Mapa</span></li>
          </ul>
        </nav>
        {/* Sin el aviso aceptado no hay panel que abrir. */}
        {user.aviso_aceptado_en && (
          <button ref={boton} type="button" className="barra-cajon" aria-expanded={cajon} aria-controls="panel-lateral"
            onClick={() => cambiarCajon(!cajon)}>
            Capas y filtros
          </button>
        )}
        <details className="perfil">
          <summary aria-label={`Perfil del ${ROLES[user.rol] ?? "usuario"}`}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="8" r="4.5" />
              <path d="M3 22c0-5 4-8 9-8s9 3 9 8z" />
            </svg>
          </summary>
          <div className="perfil-menu">
            <p>{user.username}</p>
            <button type="button" className="boton" onClick={onLogout}>Cerrar sesión</button>
          </div>
        </details>
      </header>

      <section id="mapa" className="panel-cuerpo" aria-label="Mapa interactivo">
        <PuertaAviso user={user} onAceptado={onUserChange}>
          <MapaRiesgo panelMovil={cajon} onPanelMovil={cambiarCajon} />
        </PuertaAviso>
      </section>
    </div>
  );
}
