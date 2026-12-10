// Atlas (analista y administrador): chat con el asistente que responde con el servidor QVAC de la organización.
// Cada respuesta muestra las herramientas que consultó y los datos que devolvieron, para poder verificarla.
// El historial vive en el panel (props), así no se pierde al cambiar de vista; no se guarda en ningún lado.
import { useEffect, useRef, useState } from "react";
import { preguntarAtlas } from "../services/api.js";
import { formatoNumero } from "./riesgoComun.jsx";

const MAX = 500;
const SUGERENCIAS = [
  "¿Qué zonas atiendo primero y por qué?",
  "¿Cuántos inmuebles críticos quedan después del plan en ZI-05?",
  "¿Qué sale más barato en ZI-04, mitigar o reubicar?",
  "Explícame el riesgo del inmueble con mayor puntaje.",
];

const NOMBRES = {
  ranking_zonas: "Ranking de zonas",
  plan_zona: "Plan de la zona",
  explicar_inmueble: "Explicación del inmueble",
  meta_reduccion: "Meta de reducción",
  costeo: "Costeo",
  alertas_lluvia: "Alertas por lluvia",
  resumen_zona: "Resumen de la zona",
};

const argumentos = (a) => Object.entries(a ?? {}).map(([k, v]) => `${k}: ${v}`).join(", ") || "sin argumentos";
const segundos = (ms) => new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format((ms ?? 0) / 1000);

function Herramientas({ lista }) {
  if (!lista?.length) return <p className="atlas-meta">No consultó herramientas.</p>;
  return (
    <details className="atlas-herramientas">
      <summary>Herramientas consultadas ({formatoNumero(lista.length)}) y datos que devolvieron</summary>
      <ol>
        {lista.map((h, i) => (
          <li key={i}>
            <strong>{NOMBRES[h.nombre] ?? h.nombre}</strong> <code>{h.nombre}</code>
            <span className="atlas-meta"> ({argumentos(h.argumentos)})</span>
            <pre tabIndex={0} aria-label={`Datos devueltos por ${h.nombre}`}>{JSON.stringify(h.resultado, null, 2)}</pre>
          </li>
        ))}
      </ol>
    </details>
  );
}

export function VistaAtlas({ historial, setHistorial }) {
  const [texto, setTexto] = useState("");
  const [enviando, setEnviando] = useState(false);
  const fin = useRef(null);

  useEffect(() => {
    fin.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [historial, enviando]);

  async function enviar(pregunta) {
    const p = pregunta.trim();
    if (!p || enviando) return;
    setTexto("");
    setEnviando(true);
    setHistorial((h) => [...h, { tipo: "pregunta", texto: p }]);
    try {
      const r = await preguntarAtlas(p);
      setHistorial((h) => [...h, { tipo: "respuesta", ...r }]);
    } catch (e) {
      setHistorial((h) => [...h, { tipo: "error", texto: e?.message || "El asistente no está disponible." }]);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="vista atlas">
      <header className="atlas-encabezado">
        <h2>Atlas</h2>
        <p>
          Pregunta por zonas, inmuebles, el plan, costos o alertas. Atlas consulta los datos del sistema y responde con
          el modelo de lenguaje del servidor QVAC; no calcula ni cambia el riesgo. Revisa siempre las herramientas que
          consultó.
        </p>
      </header>

      <div className="atlas-conversacion" role="log" aria-live="polite" aria-label="Conversación con Atlas">
        {historial.length === 0 && (
          <div className="atlas-sugerencias">
            <p>Prueba con una de estas preguntas:</p>
            <ul>
              {SUGERENCIAS.map((s) => (
                <li key={s}>
                  <button type="button" className="atlas-sugerencia" onClick={() => enviar(s)} disabled={enviando}>{s}</button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {historial.map((m, i) => {
          if (m.tipo === "pregunta") return <p key={i} className="atlas-mensaje atlas-pregunta"><span className="usuarios-oculto">Tú: </span>{m.texto}</p>;
          if (m.tipo === "error") return <p key={i} className="atlas-mensaje atlas-error" role="alert">{m.texto}</p>;
          return (
            <div key={i} className="atlas-mensaje atlas-respuesta">
              <span className="usuarios-oculto">Atlas: </span>
              <p className="atlas-texto">{m.respuesta}</p>
              <Herramientas lista={m.herramientas} />
              <p className="atlas-meta">Modelo {m.modelo} · {segundos(m.duracion_ms)} s</p>
            </div>
          );
        })}
        {enviando && <p className="atlas-mensaje atlas-pensando" role="status">Atlas está consultando los datos… puede tardar hasta un minuto.</p>}
        <div ref={fin} />
      </div>

      <form className="atlas-formulario" onSubmit={(e) => { e.preventDefault(); enviar(texto); }}>
        <label htmlFor="atlas-pregunta" className="usuarios-oculto">Pregunta para Atlas</label>
        <textarea id="atlas-pregunta" rows={2} maxLength={MAX} value={texto} disabled={enviando}
          placeholder="Escribe tu pregunta (Enter para enviar, Mayús + Enter para nueva línea)"
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); enviar(texto); } }} />
        <div className="atlas-acciones">
          <span className="atlas-meta">{formatoNumero(texto.length)} / {formatoNumero(MAX)}</span>
          {historial.length > 0 && (
            <button type="button" className="atlas-limpiar" onClick={() => setHistorial([])} disabled={enviando}>Nueva conversación</button>
          )}
          <button type="submit" className="boton" disabled={enviando || !texto.trim()}>{enviando ? "Consultando…" : "Preguntar"}</button>
        </div>
      </form>
    </div>
  );
}
