// Formulario de registro de persona natural (rol ciudadano). Se usa en el ingreso y en la vista ciudadana.
// Al crear la cuenta inicia sesión con las mismas credenciales y entrega el usuario a `onRegistrado`.
import { useEffect, useState } from "react";
import { EnlaceAviso } from "./avisoPrivacidad.jsx";
import { login, obtenerPublicoBarrios, registrarCiudadano } from "../services/api.js";

// Barrios distintos (sin vacíos) a partir de los agregados públicos.
export function useBarrios() {
  const [barrios, setBarrios] = useState([]);
  useEffect(() => {
    const aborto = new AbortController();
    obtenerPublicoBarrios(aborto.signal).then(
      (filas) => setBarrios([...new Set(filas.map((f) => f.barrio).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"))),
      () => {},
    );
    return () => aborto.abort();
  }, []);
  return barrios;
}

export function RegistroCiudadano({ onRegistrado }) {
  const barrios = useBarrios();
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function enviar(event) {
    event.preventDefault();
    const f = new FormData(event.target);
    const password = String(f.get("password") ?? "");
    if (password !== String(f.get("repetir") ?? "")) {
      setError("Las claves no coinciden.");
      return;
    }
    const username = String(f.get("username") ?? "").trim();
    setError("");
    setSending(true);
    try {
      await registrarCiudadano({
        username,
        password,
        barrio: String(f.get("barrio") ?? ""),
        acepta_aviso: f.get("acepta_aviso") === "on",
        acepta_notificaciones: f.get("acepta_notificaciones") === "on",
      });
      onRegistrado(await login({ username, password }));
    } catch (problem) {
      setError(problem.message);
      setSending(false);
    }
  }

  return (
    <form className="ciudadano-registro" onSubmit={enviar}>
      <label htmlFor="reg-usuario">Usuario (letras, números, punto, guion)</label>
      <input id="reg-usuario" name="username" required minLength={3} maxLength={60} pattern="[A-Za-z0-9._\-]+"
        autoComplete="username" />
      <label htmlFor="reg-clave">Clave (mínimo 12 caracteres)</label>
      <input id="reg-clave" name="password" type="password" required minLength={12} maxLength={256}
        autoComplete="new-password" />
      <label htmlFor="reg-repetir">Repetir clave</label>
      <input id="reg-repetir" name="repetir" type="password" required minLength={12} maxLength={256}
        autoComplete="new-password" />
      <label htmlFor="reg-barrio">Barrio</label>
      <select id="reg-barrio" name="barrio" required defaultValue="">
        <option value="" disabled>Elige tu barrio</option>
        {barrios.map((b) => <option key={b} value={b}>{b}</option>)}
      </select>
      <div className="ciudadano-casilla">
        <input id="reg-aviso" name="acepta_aviso" type="checkbox" required />
        <label htmlFor="reg-aviso">Acepto el aviso de privacidad</label>
        <EnlaceAviso texto="Leer el aviso" />
      </div>
      <div className="ciudadano-casilla">
        <input id="reg-alertas" name="acepta_notificaciones" type="checkbox" defaultChecked />
        <label htmlFor="reg-alertas">Quiero recibir alertas simuladas</label>
      </div>
      <p className="ciudadano-error" role="alert">{error}</p>
      <button type="submit" className="boton" disabled={sending}>
        {sending ? "Creando cuenta…" : "Crear cuenta"}
      </button>
    </form>
  );
}
