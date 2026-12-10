// Vista ciudadana sin inicio de sesión (FR-032, FR-033): mapa público, tabla y consulta por dirección o barrio.
// Solo usa endpoints públicos; nunca pide inmuebles ni eventos.
import { useRef, useState } from "react";
import { MapaCiudadano } from "../components/mapaCiudadano.jsx";
import { EnlaceAviso } from "../components/avisoPrivacidad.jsx";
import { consultarDireccion } from "../services/api.js";

const NOMBRE_TIPO = { inundacion: "Inundación", deslizamiento: "Deslizamiento", incendio_forestal: "Incendio forestal" };
const nombreTipo = (tipo) => NOMBRE_TIPO[tipo] ?? tipo ?? "Sin dato";
const nombreNivel = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");

function Recomendaciones({ lista }) {
  if (!lista?.length) return null;
  return (
    <>
      <h3>Recomendaciones</h3>
      <ul>
        {lista.map((r, n) => <li key={n}>{r}</li>)}
      </ul>
    </>
  );
}

function Resultado({ r }) {
  if (r.alcance === "direccion") {
    return (
      <>
        <p>
          Amenaza: <strong>{nombreTipo(r.tipo_amenaza)}</strong>. Nivel: <strong>{nombreNivel(r.nivel_amenaza)}</strong>.
        </p>
        <Recomendaciones lista={r.recomendaciones} />
      </>
    );
  }
  if (r.alcance === "barrio") {
    return (
      <>
        <p>{r.mensaje}</p>
        <p>
          Amenaza más alta en el barrio: <strong>{nombreTipo(r.tipo_amenaza)}</strong>, nivel{" "}
          <strong>{nombreNivel(r.nivel_amenaza)}</strong>.
        </p>
        {r.resumen_barrio?.length > 0 && (
          <div className="mapa-tabla ciudadano-resumen" tabIndex={0} role="region" aria-label="Resumen del barrio">
            <table>
              <caption>Inmuebles del barrio por amenaza y nivel</caption>
              <thead>
                <tr>
                  <th scope="col">Tipo de amenaza</th>
                  <th scope="col">Nivel</th>
                  <th scope="col">Inmuebles</th>
                </tr>
              </thead>
              <tbody>
                {r.resumen_barrio.map((f, n) => (
                  <tr key={n}>
                    <th scope="row">{nombreTipo(f.tipo_amenaza)}</th>
                    <td>{nombreNivel(f.nivel_amenaza)}</td>
                    <td>{String(f.inmuebles)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Recomendaciones lista={r.recomendaciones} />
      </>
    );
  }
  return (
    <>
      <p>{r.mensaje}</p>
      <Recomendaciones lista={r.recomendaciones} />
    </>
  );
}

export function CiudadanoLayout() {
  const [sending, setSending] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [error, setError] = useState("");
  const aborto = useRef(null);

  async function enviar(event) {
    event.preventDefault();
    const direccion = String(new FormData(event.target).get("direccion") ?? "").trim();
    if (direccion.length < 3) {
      setResultado(null);
      setError("Escribe al menos 3 caracteres.");
      return;
    }
    aborto.current?.abort();
    aborto.current = new AbortController();
    setError("");
    setResultado(null);
    setSending(true);
    try {
      setResultado(await consultarDireccion(direccion, aborto.current.signal));
    } catch (problem) {
      if (problem?.name !== "AbortError") setError(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="ciudadano">
      <header className="ciudadano-cabecera">
        <h1>Consulta el riesgo de tu zona</h1>
        <p className="ciudadano-banner">
          Los datos de este prototipo son sintéticos (no corresponden a personas reales).
        </p>
        <p className="ciudadano-fila">
          <EnlaceAviso />
          <strong className="ciudadano-emergencia">En emergencia llama al 123</strong>
          <a className="ciudadano-enlace" href="#/ingreso">Ingreso para funcionarios</a>
        </p>
      </header>

      <section className="ciudadano-bloque" aria-labelledby="ciudadano-consulta">
        <h2 id="ciudadano-consulta">Consulta por dirección o barrio</h2>
        <form className="ciudadano-form" onSubmit={enviar}>
          <label htmlFor="ciudadano-direccion">Escribe tu dirección o el nombre de tu barrio</label>
          <div className="ciudadano-campo">
            <input id="ciudadano-direccion" name="direccion" type="text" required minLength={3} maxLength={200}
              autoComplete="off" />
            <button type="submit" className="boton" disabled={sending}>
              {sending ? "Consultando…" : "Consultar"}
            </button>
          </div>
        </form>
        <div className="ciudadano-resultado" aria-live="polite">
          {error && <p className="ciudadano-error">{error}</p>}
          {resultado && <Resultado r={resultado} />}
        </div>
      </section>

      <section className="ciudadano-bloque" aria-labelledby="ciudadano-mapa">
        <h2 id="ciudadano-mapa">Mapa de zonas de amenaza</h2>
        <MapaCiudadano />
      </section>
    </div>
  );
}
