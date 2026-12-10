// Pantalla que se ve con la sesión iniciada.
import { getLoginHistory } from "../services/storage.js";

export function HomeLayout({ session, onLogout }) {
  const date = new Date(session.loginAt).toLocaleString("es-CO");

  return (
    <div className="caja deco">
      <div className="abanico" aria-hidden="true" />
      <div className="tarjeta">
        <h1>BIENVENIDO</h1>
        <p className="nombre">{session.user.nombre}</p>
        <p className="detalle">
          Sesión iniciada: {date} · Inicios guardados en este navegador: {getLoginHistory().length}
        </p>
        <button type="button" className="boton" onClick={onLogout}>Cerrar sesión</button>
      </div>
    </div>
  );
}
