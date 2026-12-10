// Ficha de un inmueble (analista y administrador): datos físicos, amenaza, riesgo con sus cuatro componentes,
// medida del plan, seguimiento y población en totales. Nunca muestra datos por hogar. Se abre como panel a la
// derecha; Escape o «Cerrar» lo cierra y el foco vuelve a donde estaba.
import { useEffect, useRef, useState } from "react";
import { obtenerInmueble, obtenerSeguimiento } from "../services/api.js";
import { nombreNivel, nombreTipo, texto } from "./mapaComun.js";
import { InsigniaNivel, formatoNumero } from "./riesgoComun.jsx";

const sino = (v) => (v === null || v === undefined ? "Sin dato" : v ? "Sí" : "No");
const numero = (v, sufijo = "") => (v === null || v === undefined ? "Sin dato" : `${formatoNumero(v)}${sufijo}`);
const fecha = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? texto(iso) : d.toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" });
};

function Datos({ filas }) {
  return (
    <dl className="ficha-datos">
      {filas.map(([etiqueta, valor]) => (
        <div key={etiqueta}>
          <dt>{etiqueta}</dt>
          <dd>{valor}</dd>
        </div>
      ))}
    </dl>
  );
}

const COMPONENTES = [
  ["amenaza", "Amenaza"], ["vuln_fisica", "Vulnerabilidad física"], ["vuln_social", "Vulnerabilidad social"], ["exposicion", "Exposición"],
];

export function FichaInmueble({ id, onCerrar }) {
  const [inm, setInm] = useState(null);
  const [historial, setHistorial] = useState(null); // { estado_actual, historial } | "error"
  const [error, setError] = useState("");
  const titulo = useRef(null);

  useEffect(() => {
    setInm(null);
    setHistorial(null);
    setError("");
    const control = new AbortController();
    obtenerInmueble(id, control.signal).then(setInm).catch((p) => p.name !== "AbortError" && setError(p.message));
    obtenerSeguimiento(id, control.signal).then(setHistorial).catch((p) => p.name !== "AbortError" && setHistorial("error"));
    return () => control.abort();
  }, [id]);

  useEffect(() => {
    titulo.current?.focus();
  }, [id]);

  const pob = inm?.poblacion;
  const hayRiesgo = inm && inm.puntaje !== null && inm.puntaje !== undefined;

  return (
    <aside className="ficha" role="dialog" aria-modal="false" aria-labelledby="ficha-titulo"
      onKeyDown={(e) => { if (e.key === "Escape") onCerrar(); }}>
      <header className="ficha-cabeza">
        <h2 id="ficha-titulo" ref={titulo} tabIndex={-1}>Ficha del inmueble {id}</h2>
        <button type="button" className="boton" onClick={onCerrar}>Cerrar ficha</button>
      </header>
      <div className="ficha-cuerpo">
        {error && <p className="vista-error" role="alert">{error}</p>}
        {!inm && !error && <p role="status">Cargando…</p>}
        {inm && (
          <>
            <p className="ficha-direccion">{texto(inm.direccion_aprox)} · {texto(inm.barrio)}, {texto(inm.localidad)}</p>

            <section aria-labelledby="ficha-riesgo">
              <h3 id="ficha-riesgo">Riesgo</h3>
              {hayRiesgo ? (
                <>
                  <p className="ficha-puntaje">
                    <strong>{formatoNumero(inm.puntaje)}</strong> puntos <InsigniaNivel nivel={inm.nivel_riesgo} />
                    <span> · posición {inm.posicion} de mayor a menor riesgo</span>
                  </p>
                  <ul className="ficha-barras" aria-label="Componentes del riesgo, de 0 a 100">
                    {COMPONENTES.map(([clave, etiqueta]) => (
                      <li key={clave}>
                        <label htmlFor={`ficha-${clave}`}>{etiqueta}</label>
                        <progress id={`ficha-${clave}`} max={100} value={inm[clave] ?? 0} />
                        <span className="ficha-valor">{inm[clave] ?? "—"}</span>
                      </li>
                    ))}
                  </ul>
                  {inm.top_variables.length > 0 && (
                    <>
                      <h4>Lo que más pesa</h4>
                      <ol className="ficha-top">
                        {inm.top_variables.map((v) => <li key={v}>{v}</li>)}
                      </ol>
                    </>
                  )}
                </>
              ) : (
                <p>El riesgo de este inmueble no está disponible: el modelo no se ha calculado o está desactualizado.</p>
              )}
            </section>

            <section aria-labelledby="ficha-plan">
              <h3 id="ficha-plan">Plan y seguimiento</h3>
              {inm.medida ? (
                <>
                  <Datos filas={[
                    ["Medida", inm.medida],
                    ["Regla", `${inm.regla_id}${inm.regla_texto ? `: ${inm.regla_texto}` : ""}`],
                    ["Después del plan", inm.nivel_despues ? `${nombreNivel(inm.nivel_despues)} (${numero(inm.puntaje_despues)} puntos)` : "Sin dato"],
                  ]} />
                  <p className="vista-nota">El efecto del plan es una estimación basada en supuestos, no una medición.</p>
                </>
              ) : <p>El plan no está disponible para este inmueble (aún no se calcula o se está recalculando).</p>}
              {historial === "error" && <p className="vista-nota">No se pudo cargar el seguimiento.</p>}
              {historial && historial !== "error" && (
                <>
                  <p><strong>Estado actual:</strong> {historial.estado_actual ? nombreNivel(historial.estado_actual) : "Sin seguimiento"}</p>
                  {historial.historial.length > 0 && (
                    <ol className="ficha-historial" aria-label="Historial de seguimiento, del más reciente al más antiguo">
                      {historial.historial.map((h) => (
                        <li key={h.id}>
                          <strong>{nombreNivel(h.estado)}</strong> · {fecha(h.fecha)}
                          {h.nota && <span> · {h.nota}</span>}
                        </li>
                      ))}
                    </ol>
                  )}
                </>
              )}
            </section>

            <section aria-labelledby="ficha-fisico">
              <h3 id="ficha-fisico">Datos físicos</h3>
              <Datos filas={[
                ["Material", texto(inm.material_predominante)], ["Estado estructural", texto(inm.estado_estructural)],
                ["Pisos", numero(inm.num_pisos)], ["Año de construcción", texto(inm.anio_construccion_aprox)],
                ["Área construida", numero(inm.area_construida_m2, " m²")], ["Alcantarillado", sino(inm.tiene_alcantarillado)],
                ["Muro de contención", sino(inm.tiene_muro_contencion)], ["Uso", texto(inm.uso)],
                ["Ocupación", texto(inm.tipo_ocupacion)], ["Zona", texto(inm.id_zona)],
                ["Coordenadas", inm.latitud != null && inm.longitud != null ? `${inm.latitud.toFixed(5)}, ${inm.longitud.toFixed(5)}` : "Sin dato"],
              ]} />
              {inm.dato_imputado && (
                <p className="vista-nota">Dato imputado: material o estado rellenados con el valor más frecuente de la zona.</p>
              )}
            </section>

            <section aria-labelledby="ficha-amenaza">
              <h3 id="ficha-amenaza">Amenaza</h3>
              <Datos filas={[
                ["Tipo", nombreTipo(inm.tipo_amenaza)], ["Nivel", nombreNivel(inm.nivel_amenaza)],
                ["Pendiente del terreno", numero(inm.pendiente_terreno_pct, " %")],
                ["Distancia al cauce", numero(inm.distancia_cauce_m, " m")],
                ["Distancia a la vegetación", numero(inm.distancia_vegetacion_m, " m")],
                ["Eventos previos", numero(inm.eventos_previos)],
              ]} />
            </section>

            <section aria-labelledby="ficha-personas">
              <h3 id="ficha-personas">Personas (totales)</h3>
              {pob ? (
                <>
                  <Datos filas={[
                    ["Hogares", numero(pob.num_hogares)], ["Personas", numero(pob.num_personas)],
                    ["Menores de 5 años", numero(pob.menores_5)], ["Adultos mayores", numero(pob.adultos_mayores)],
                    ["Personas con discapacidad", numero(pob.personas_discapacidad)],
                  ]} />
                  <p className="vista-nota">Solo totales por inmueble; una persona puede estar en más de una categoría.</p>
                </>
              ) : <p>Sin datos de población.</p>}
            </section>
          </>
        )}
      </div>
    </aside>
  );
}
