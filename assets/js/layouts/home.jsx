// Pantalla que se ve con la sesión iniciada. Los datos vienen de /api/auth/yo.
import { useState } from "react";
import { aceptarAviso } from "../services/api.js";
import { TextoAviso } from "../components/avisoPrivacidad.jsx";

export function HomeLayout({ user, onUserChange, onLogout }) {
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function accept() {
    setError("");
    setSending(true);
    try {
      const updated = await aceptarAviso();
      onUserChange({ ...user, aviso_aceptado_en: updated.aviso_aceptado_en });
    } catch (problem) {
      setError(problem.message);
      setSending(false);
    }
  }

  return (
    <div className="caja deco">
      <div className="abanico" aria-hidden="true" />
      <div className="tarjeta">
        <h1>BIENVENIDO</h1>
        <p className="nombre">{user.username}</p>
        <p className="detalle">Rol: {user.rol}</p>
        {!user.aviso_aceptado_en && (
          <>
            <p className="detalle">Aún no has aceptado el aviso de privacidad.</p>
            <TextoAviso />
            <p className="error" role="alert">{error}</p>
            <button type="button" className="boton" onClick={accept} disabled={sending}>
              Aceptar aviso de privacidad
            </button>
          </>
        )}
        <button type="button" className="boton" onClick={onLogout}>Cerrar sesión</button>
      </div>
    </div>
  );
}
