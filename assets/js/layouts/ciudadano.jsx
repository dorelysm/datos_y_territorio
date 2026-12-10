// Vista ciudadana sin inicio de sesión (FR-032, FR-033): mapa público, tabla y consulta por dirección o barrio.
// Solo usa endpoints públicos; nunca pide inmuebles ni eventos.
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { MapaCiudadano } from "../components/mapaCiudadano.jsx";
import { EnlaceAviso, PuertaAviso } from "../components/avisoPrivacidad.jsx";
import { RegistroCiudadano, useBarrios } from "../components/registroCiudadano.jsx";
import {
  consultarDireccion, guardarPerfilCiudadano, marcarNotificacionLeida, obtenerNotificaciones,
  obtenerPerfilCiudadano,
} from "../services/api.js";

// La simulación (GSAP, Framer Motion) solo se descarga cuando alguien la abre.
const FireRiskSimulation = lazy(() =>
  import("../alerta/FireRiskSimulation.jsx").then((m) => ({ default: m.FireRiskSimulation })));
const FloodSimulation = lazy(() =>
  import("../alerta/FloodSimulation.jsx").then((m) => ({ default: m.FloodSimulation })));

const NOMBRE_TIPO = { inundacion: "Inundación", deslizamiento: "Deslizamiento", incendio_forestal: "Incendio forestal" };
const nombreTipo = (tipo) => NOMBRE_TIPO[tipo] ?? tipo ?? "Sin dato";
const nombreNivel = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");

// Cada simulación se ofrece solo si la dirección o el barrio consultado registra esa amenaza.
const ORDEN_NIVEL = ["baja", "media", "alta", "critica", "crítica"];
const tieneRiesgo = (r, tipo) =>
  r.tipo_amenaza === tipo || Boolean(r.resumen_barrio?.some((f) => f.tipo_amenaza === tipo));
// Nivel más alto de esa amenaza en el resultado (dirección o resumen del barrio).
function nivelDe(r, tipo) {
  const niveles = [
    ...(r.tipo_amenaza === tipo ? [r.nivel_amenaza] : []),
    ...(r.resumen_barrio ?? []).filter((f) => f.tipo_amenaza === tipo).map((f) => f.nivel_amenaza),
  ].filter(Boolean);
  return niveles.sort((a, b) => ORDEN_NIVEL.indexOf(b) - ORDEN_NIVEL.indexOf(a))[0];
}

function Recomendaciones({ lista }) {
  if (!lista?.length) return null;
  return (
    <>
      {/* Destino del botón final de las simulaciones. */}
      <h3 id="ciudadano-recomendaciones" tabIndex={-1}>Recomendaciones</h3>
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

const fechaLarga = (iso) => new Date(iso).toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" });

// Alertas simuladas del ciudadano: se actualizan al abrir, cada 60 s y con el botón.
function MisAlertas() {
  const [lista, setLista] = useState(null);
  const [error, setError] = useState("");
  const cargar = useCallback(async (signal) => {
    try {
      setLista(await obtenerNotificaciones(signal));
      setError("");
    } catch (problem) {
      if (problem?.name !== "AbortError") setError(problem.message);
    }
  }, []);
  useEffect(() => {
    const aborto = new AbortController();
    cargar(aborto.signal);
    const timer = setInterval(() => cargar(aborto.signal), 60000);
    return () => {
      aborto.abort();
      clearInterval(timer);
    };
  }, [cargar]);

  async function marcar(id) {
    try {
      const n = await marcarNotificacionLeida(id);
      setLista((actual) => actual.map((x) => (x.id === id ? n : x)));
    } catch (problem) {
      setError(problem.message);
    }
  }

  return (
    <section className="ciudadano-bloque" aria-labelledby="ciudadano-alertas">
      <h2 id="ciudadano-alertas">Mis alertas (simulación)</h2>
      <p>
        <button type="button" className="boton" onClick={() => cargar()}>Actualizar</button>
      </p>
      <div className="ciudadano-resultado" aria-live="polite">
        {error && <p className="ciudadano-error">{error}</p>}
        {lista && lista.length === 0 && !error && <p>Aún no tienes alertas.</p>}
        {lista?.length > 0 && (
          <ul className="ciudadano-alertas">
            {lista.map((n) => (
              <li key={n.id} className={n.leida_en ? "ciudadano-alerta" : "ciudadano-alerta ciudadano-alerta-nueva"}>
                <h3>
                  {n.titulo} <span className="ciudadano-insignia">Simulación</span>
                </h3>
                <p className="ciudadano-fecha">{fechaLarga(n.creada_en)}{n.leida_en ? "" : " · Sin leer"}</p>
                <p>{n.mensaje}</p>
                {!n.leida_en && (
                  <button type="button" className="boton" onClick={() => marcar(n.id)}>Marcar como leída</button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function Preferencias() {
  const barrios = useBarrios();
  const [perfil, setPerfil] = useState(null);
  const [mensaje, setMensaje] = useState("");
  const [sending, setSending] = useState(false);
  useEffect(() => {
    const aborto = new AbortController();
    obtenerPerfilCiudadano(aborto.signal).then(setPerfil, (p) => p?.name !== "AbortError" && setMensaje(p.message));
    return () => aborto.abort();
  }, []);

  async function guardar(event) {
    event.preventDefault();
    const f = new FormData(event.target);
    const cambios = { acepta_notificaciones: f.get("acepta_notificaciones") === "on" };
    if (f.get("barrio")) cambios.barrio = String(f.get("barrio"));
    setSending(true);
    setMensaje("");
    try {
      setPerfil(await guardarPerfilCiudadano(cambios));
      setMensaje("Preferencias guardadas.");
    } catch (problem) {
      setMensaje(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <section className="ciudadano-bloque" aria-labelledby="ciudadano-prefs">
      <h2 id="ciudadano-prefs">Mis preferencias</h2>
      {perfil && (
        <form className="ciudadano-registro" onSubmit={guardar}>
          <label htmlFor="pref-barrio">Barrio</label>
          <select id="pref-barrio" name="barrio" defaultValue={perfil.barrio ?? ""}>
            <option value="">Sin barrio</option>
            {barrios.map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
          <div className="ciudadano-casilla">
            <input id="pref-alertas" name="acepta_notificaciones" type="checkbox"
              defaultChecked={perfil.acepta_notificaciones} />
            <label htmlFor="pref-alertas">Quiero recibir alertas simuladas</label>
          </div>
          <button type="submit" className="boton" disabled={sending}>Guardar</button>
        </form>
      )}
      <p className="ciudadano-resultado" aria-live="polite">{mensaje}</p>
    </section>
  );
}

export function CiudadanoLayout({ user, onLogout, onUserChange }) {
  const [sending, setSending] = useState(false);
  const [resultado, setResultado] = useState(null);
  const [error, setError] = useState("");
  const aborto = useRef(null);
  const [simulando, setSimulando] = useState(false);
  const [inundando, setInundando] = useState(false);

  // Cierra la simulación y lleva a las recomendaciones completas del resultado.
  function verRecomendaciones(cerrar) {
    cerrar(false);
    // Tras cerrar, la ventana devuelve el foco en el siguiente cuadro; se espera a que termine.
    setTimeout(() => {
      const destino = document.getElementById("ciudadano-recomendaciones");
      destino?.scrollIntoView({ behavior: "smooth", block: "start" });
      destino?.focus({ preventScroll: true });
    }, 50);
  }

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
        {user && (
          <p className="ciudadano-fila">
            <strong>Hola, {user.username}</strong>
            <button type="button" className="boton" onClick={onLogout}>Cerrar sesión</button>
          </p>
        )}
        <h1>Consulta el riesgo de tu zona</h1>
        <p className="ciudadano-banner">
          Los datos de este prototipo son sintéticos (no corresponden a personas reales).
        </p>
        <p className="ciudadano-fila">
          <EnlaceAviso />
          <strong className="ciudadano-emergencia">En emergencia llama al 123</strong>
          {!user && <a className="ciudadano-enlace" href="#/ingreso">Ingreso para funcionarios</a>}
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
        {resultado && (tieneRiesgo(resultado, "incendio_forestal") || tieneRiesgo(resultado, "inundacion")) && (
          <p className="ciudadano-simulaciones">
            {tieneRiesgo(resultado, "incendio_forestal") && (
              <button type="button" className="boton" onClick={() => setSimulando(true)}>
                Simulación de incendio
              </button>
            )}
            {tieneRiesgo(resultado, "inundacion") && (
              <button type="button" className="boton" onClick={() => setInundando(true)}>
                Simulación de inundación
              </button>
            )}
          </p>
        )}
        {simulando && (
          <Suspense fallback={<p role="status">Cargando simulación…</p>}>
            <FireRiskSimulation
              isSimulationActive
              barrio={resultado?.barrio}
              recomendaciones={resultado?.recomendaciones}
              onClose={() => setSimulando(false)}
              onVerPlan={() => verRecomendaciones(setSimulando)}
            />
          </Suspense>
        )}
        {inundando && (
          <Suspense fallback={<p role="status">Cargando simulación…</p>}>
            <FloodSimulation
              barrio={resultado?.barrio}
              nivel={resultado && nivelDe(resultado, "inundacion")}
              recomendaciones={resultado?.recomendaciones}
              onClose={() => setInundando(false)}
              onVerPlan={() => verRecomendaciones(setInundando)}
            />
          </Suspense>
        )}
      </section>

      {!user && (
        <section className="ciudadano-bloque" aria-labelledby="ciudadano-alertas-anon">
          <h2 id="ciudadano-alertas-anon">Recibe alertas de riesgo en tu barrio (simulación)</h2>
          <p>
            Las alertas son una simulación: se ven dentro de la aplicación y no se envía ningún mensaje real.{" "}
            <a className="ciudadano-enlace" href="#/ingreso">Ya tengo cuenta: iniciar sesión</a>
          </p>
          <details className="ciudadano-detalles">
            <summary>Crear cuenta (persona natural)</summary>
            <RegistroCiudadano onRegistrado={onUserChange} />
          </details>
        </section>
      )}

      {user && (
        <PuertaAviso user={user} onAceptado={onUserChange}>
          <MisAlertas />
          <Preferencias />
        </PuertaAviso>
      )}

      <section className="ciudadano-bloque" aria-labelledby="ciudadano-mapa">
        <h2 id="ciudadano-mapa">Mapa de zonas de amenaza</h2>
        <MapaCiudadano />
      </section>
    </div>
  );
}
