// Formulario compacto del administrador: simula una alerta para los ciudadanos de un barrio (no envía nada real).
import { useState } from "react";
import { useBarrios } from "./registroCiudadano.jsx";
import { simularAlerta } from "../services/api.js";

export function SimularAlerta() {
  const barrios = useBarrios();
  const [mensaje, setMensaje] = useState("");
  const [sending, setSending] = useState(false);

  async function enviar(event) {
    event.preventDefault();
    const f = new FormData(event.target);
    setSending(true);
    setMensaje("");
    try {
      const r = await simularAlerta({
        barrio: String(f.get("barrio") ?? ""),
        tipo_amenaza: String(f.get("tipo_amenaza")),
        nivel_amenaza: String(f.get("nivel_amenaza")),
      });
      setMensaje(`Se notificó a ${r.notificados} ${r.notificados === 1 ? "persona" : "personas"} (simulación).`);
    } catch (problem) {
      setMensaje(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <details className="ciudadano-simular">
      <summary>Simular alerta para ciudadanos</summary>
      <form onSubmit={enviar}>
        <label htmlFor="sim-barrio">Barrio</label>
        <select id="sim-barrio" name="barrio" required defaultValue="">
          <option value="" disabled>Elige un barrio</option>
          {barrios.map((b) => <option key={b} value={b}>{b}</option>)}
        </select>
        <label htmlFor="sim-tipo">Tipo de amenaza</label>
        <select id="sim-tipo" name="tipo_amenaza" defaultValue="inundacion">
          <option value="inundacion">Inundación</option>
          <option value="deslizamiento">Deslizamiento</option>
          <option value="incendio_forestal">Incendio forestal</option>
        </select>
        <label htmlFor="sim-nivel">Nivel</label>
        <select id="sim-nivel" name="nivel_amenaza" defaultValue="alta">
          <option value="alta">Alta</option>
          <option value="media">Media</option>
          <option value="baja">Baja</option>
        </select>
        <button type="submit" className="boton" disabled={sending}>Simular alerta</button>
      </form>
      <p aria-live="polite">{mensaje}</p>
    </details>
  );
}
