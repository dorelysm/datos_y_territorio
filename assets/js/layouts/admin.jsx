// Panel de analista y administrador: cabecera, mapa interactivo y Edificio García.
// Las herramientas de administración llegan después.
import { SimularAlerta } from "../components/simularAlerta.jsx";
import { MapaRiesgo } from "../components/mapaRiesgo.jsx";
import { PuertaAviso } from "../components/avisoPrivacidad.jsx";

const ROLES = { administrador: "administrador", analista: "analista" };

export function AdminLayout({ user, onLogout, onUserChange }) {
  return (
    <div className="tablero">
      <header className="tablero-cabecera">
        <h1 className="tablero-marca">
          <img src="/assets/images/logo.png" alt="Datos y Territorios" />
        </h1>
        <div className="tablero-aviso">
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
        </div>
      </header>

      <section id="mapa" className="mapa" aria-label="Mapa interactivo">
        <PuertaAviso user={user} onAceptado={onUserChange}>
          <MapaRiesgo />
        </PuertaAviso>
      </section>

      {user.rol === "administrador" && (
        <PuertaAviso user={user} onAceptado={onUserChange}>
          <SimularAlerta />
        </PuertaAviso>
      )}

      <img className="tablero-edificio" src="/assets/images/edificio-garcia.png" alt="" />

      <svg className="colinas" viewBox="0 0 1440 200" preserveAspectRatio="none" aria-hidden="true">
        <path className="colina-mostaza" d="M0 90C180 10 360 40 540 100S900 170 1100 90s280-50 340-20v130H0Z" />
        <path className="colina-beige" d="M0 150c200-60 380-20 560 10s330 20 520-30 280-30 360 10v60H0Z" />
      </svg>
    </div>
  );
}
