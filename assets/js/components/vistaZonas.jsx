// Zonas (analista y administrador): zonas en el orden de prioridad del plan; al elegir una se explica por qué
// tiene esa prioridad, qué medidas la mitigan y a cuántas personas afecta. Solo totales por zona, sin hogares.
import { useEffect, useMemo, useState } from "react";
import { obtenerPlan, obtenerResumenPlan, obtenerRiesgoZonas } from "../services/api.js";
import { DiamanteRiesgo } from "./diamanteRiesgo.jsx";
import { nombreTipo, texto } from "./mapaComun.js";
import { InsigniaNivel, formatoCOP, formatoNumero } from "./riesgoComun.jsx";

// La regla llega como "R1: texto de la regla. (n)": la tabla muestra el código y la lista de abajo el texto.
const idRegla = (r) => (r ? String(r).split(":")[0].trim() : "—");
const textoRegla = (r) => String(r ?? "").replace(/^R\w*:\s*/, "").replace(/\s*\(\d+\)\s*$/, "");

const MENSAJE_409 = "El plan se está recalculando o aún no se ha calculado.";
const NOTA_ANTIGUA = "Recalcula el plan para ver la justificación completa.";
const dec = (n) => (n === null || n === undefined ? "Sin dato" : new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format(n));
const plural = (n, uno, varios) => `${formatoNumero(n)} ${n === 1 ? uno : varios}`;

function Kpi({ etiqueta, valor, nota }) {
  return (
    <li className="kpi">
      <span className="kpi-etiqueta">{etiqueta}</span>
      <strong className="kpi-valor">{valor}</strong>
      {nota && <span className="kpi-nota">{nota}</span>}
    </li>
  );
}

function frasePrioridad(z, j) {
  const n = j.por_nivel ?? {};
  const partes = [`Ocupa el puesto ${z.posicion} de ${j.zonas_total ?? "—"} porque concentra ${plural(n["crítico"] ?? 0, "inmueble crítico", "inmuebles críticos")}`
    + ` y ${formatoNumero(n.alto ?? 0)} ${n.alto === 1 ? "alto" : "altos"} (puntaje medio ${dec(j.puntaje_medio)}; máximo ${dec(j.puntaje_max)})`];
  return partes.join("");
}

export function VistaZonas({ onVerInmuebles }) {
  const [datos, setDatos] = useState(null); // { resumen, plan, riesgo }
  const [estado, setEstado] = useState("cargando"); // cargando | listo | pendiente | error
  const [error, setError] = useState("");
  const [elegida, setElegida] = useState(null);

  useEffect(() => {
    const control = new AbortController();
    Promise.all([obtenerResumenPlan(control.signal), obtenerPlan(control.signal), obtenerRiesgoZonas(control.signal)])
      .then(([resumen, plan, riesgo]) => {
        setDatos({ resumen, plan, riesgo });
        setEstado("listo");
      })
      .catch((problem) => {
        if (problem.name === "AbortError") return;
        if (problem.status === 409) setEstado("pendiente");
        else {
          setError(problem.message);
          setEstado("error");
        }
      });
    return () => control.abort();
  }, []);

  const zonas = useMemo(() => [...(datos?.resumen?.zonas ?? [])].sort((a, b) => a.posicion - b.posicion), [datos]);
  const riesgoPorZona = useMemo(() => new Map((datos?.riesgo ?? []).map((r) => [r.id_zona, r])), [datos]);

  if (estado === "cargando") return <div className="vista"><p role="status">Cargando las zonas…</p></div>;
  if (estado === "pendiente") return <div className="vista"><p className="vista-tarjeta" role="status">{MENSAJE_409}</p></div>;
  if (estado === "error") return <div className="vista"><p className="vista-tarjeta vista-error" role="alert">{error || "No se pudieron cargar las zonas."}</p></div>;
  if (!zonas.length) return <div className="vista"><p className="vista-tarjeta" role="status">No hay zonas en el plan.</p></div>;

  const z = zonas.find((x) => x.id_zona === elegida) ?? zonas[0];
  const r = datos.resumen;
  const j = z.justificacion;
  const p = z.poblacion;
  const r2 = riesgoPorZona.get(z.id_zona);
  const grupos = datos.plan.filter((f) => f.id_zona === z.id_zona);
  const mvr = (r.costos?.mitigar_vs_reubicar ?? []).find((x) => x.id_zona === z.id_zona);
  const niveles = r2?.niveles ?? j?.por_nivel ?? {};
  const nivelesDe = (id, acento) => niveles[id] ?? niveles[acento] ?? 0;

  return (
    <div className="vista vista-zonas">
      <div className="zonas-disposicion">
        <nav className="vista-tarjeta zonas-indice" aria-label="Zonas por prioridad">
          <h2 id="zonas-titulo">Zonas por prioridad</h2>
          <ol className="zonas-orden">
            {zonas.map((x) => (
              <li key={x.id_zona}>
                <button type="button" className="zonas-opcion" aria-pressed={x.id_zona === z.id_zona}
                  onClick={() => setElegida(x.id_zona)}>
                  <span className="zonas-opcion-titulo">{x.posicion}. {x.id_zona}</span>
                  <span className="zonas-opcion-meta">{nombreTipo(x.tipo_amenaza)}</span>
                  <span className="zonas-opcion-meta">
                    {formatoNumero(x.criticos_antes)} {x.criticos_antes === 1 ? "crítico" : "críticos"} · {formatoNumero(x.poblacion?.personas)} personas
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </nav>

        <div className="zonas-detalle-vista">
          <section className="vista-tarjeta" aria-labelledby="zona-cabecera">
            <h2 id="zona-cabecera">{z.id_zona} · {nombreTipo(z.tipo_amenaza)} · Prioridad {z.posicion} de {zonas.length}</h2>
            <div className="zonas-cabecera">
              {r2 && <DiamanteRiesgo size="sm" amenaza={r2.amenaza} fisica={r2.vuln_fisica} social={r2.vuln_social}
                exposicion={r2.exposicion} titulo={`Promedio de la zona ${z.id_zona}`} />}
              <ul className="zonas-niveles" aria-label="Inmuebles por nivel de riesgo">
                {[["crítico", "critico"], ["alto", "alto"], ["medio", "medio"], ["bajo", "bajo"]].map(([nivel, sinTilde]) => (
                  <li key={nivel}><InsigniaNivel nivel={nivel} /> <strong>{formatoNumero(nivelesDe(sinTilde, nivel))}</strong></li>
                ))}
              </ul>
            </div>
            {!j && <p className="vista-nota" role="status">{NOTA_ANTIGUA}</p>}
          </section>

          <section className="vista-tarjeta" aria-labelledby="zona-porque">
            <h3 id="zona-porque">Por qué esta prioridad</h3>
            {j ? (
              <>
                <p>
                  {frasePrioridad(z, j)}
                  {p ? `, con ${plural(p.vulnerables_critico_alto, "persona vulnerable", "personas vulnerables")} en riesgo crítico o alto` : ""}
                  {` y ${plural(j.eventos, "evento registrado", "eventos registrados")}.`}
                  {j.califica_obra ? " Califica para una obra colectiva." : " No califica para una obra colectiva."}
                </p>
                <p>
                  Índice de prioridad <strong>{dec(j.prioridad)}</strong> = riesgo ponderado <strong>{dec(j.riesgo_ponderado)}</strong> + aporte
                  de eventos <strong>{dec(j.aporte_eventos)}</strong>.
                </p>
                <p className="vista-nota">
                  Suma de los puntajes de los inmuebles críticos y altos, aumentados según la proporción de personas vulnerables,
                  más hasta 10 puntos por la frecuencia de eventos.
                </p>
              </>
            ) : <p className="vista-nota">{NOTA_ANTIGUA}</p>}
          </section>

          <section className="vista-tarjeta" aria-labelledby="zona-plan">
            <h3 id="zona-plan">Plan de mitigación</h3>
            <div className="vista-scroll" tabIndex={0} role="region" aria-label={`Medidas de la zona ${z.id_zona}`}>
              <table className="vista-tabla">
                <caption className="usuarios-oculto">Grupos del plan de la zona {z.id_zona}</caption>
                <thead>
                  <tr>
                    <th scope="col" className="num">Orden</th>
                    <th scope="col">Medida</th>
                    <th scope="col">Regla</th>
                    <th scope="col" className="num">Inmuebles</th>
                    <th scope="col" className="num">Personas</th>
                    <th scope="col" className="num">Vulnerables</th>
                    <th scope="col" className="num">Críticos antes → después</th>
                    <th scope="col" className="num">Costo</th>
                  </tr>
                </thead>
                <tbody>
                  {grupos.map((f) => (
                    <tr key={f.orden}>
                      <td className="num">{f.orden}</td>
                      <th scope="row">{texto(f.medida)}</th>
                      <td className="sin-corte">{idRegla(f.regla)}</td>
                      <td className="num">{formatoNumero(f.inmuebles)}</td>
                      <td className="num">{formatoNumero(f.personas)}</td>
                      <td className="num">{formatoNumero(f.personas_vulnerables)}</td>
                      <td className="num">{formatoNumero(f.criticos_antes)} → {formatoNumero(f.criticos_despues)}</td>
                      <td className="num">{formatoCOP(f.costo_estimado)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <dl className="zonas-reglas">
              {grupos.filter((f) => f.regla).map((f) => (
                <div key={f.orden}>
                  <dt>{idRegla(f.regla)} · {texto(f.medida)}</dt>
                  <dd>{textoRegla(f.regla)}</dd>
                </div>
              ))}
            </dl>
            {z.zona_con_obra && (
              <p>
                Obra colectiva: <strong>{texto(z.obra)}</strong>
                {z.obra_cantidad ? ` (${dec(z.obra_cantidad)} ${z.obra_unidad ?? ""})` : ""}, costo {formatoCOP(z.obra_costo)}.
              </p>
            )}
            <p>
              Inmuebles críticos: <strong>{formatoNumero(z.criticos_antes)} → {formatoNumero(z.criticos_despues)}</strong>
              {z.reduccion_pct !== null && z.reduccion_pct !== undefined ? ` (reducción de ${dec(z.reduccion_pct)} %)` : ""}.
              {" "}Costo total: <strong>{formatoCOP(z.costo)}</strong>; por persona protegida: <strong>{formatoCOP(z.costo_por_persona_protegida)}</strong>.
            </p>
            {z.alerta_costo && (
              <p className="alerta-costo" role="note"><span aria-hidden="true">⚠ </span>{z.alerta_costo}</p>
            )}
            {mvr && (
              <p className="vista-nota">
                Mitigar frente a reubicar: {formatoNumero(mvr.inmuebles_mitigar)} inmuebles a mitigar por {formatoCOP(mvr.costo_mitigar)}
                {" "}(reubicarlos costaría {formatoCOP(mvr.costo_si_se_reubicara_lo_mitigado)}); {formatoNumero(mvr.inmuebles_reubicar)} a reubicar
                por {formatoCOP(mvr.costo_reubicar)}.
              </p>
            )}
          </section>

          <section className="vista-tarjeta" aria-labelledby="zona-personas">
            <h3 id="zona-personas">Personas afectadas</h3>
            {p ? (
              <ul className="kpis" aria-label={`Personas de la zona ${z.id_zona}`}>
                <Kpi etiqueta="Personas en la zona" valor={formatoNumero(p.personas)} />
                <Kpi etiqueta="Personas en riesgo crítico o alto" valor={formatoNumero(p.personas_critico_alto)} />
                <Kpi etiqueta="Vulnerables" valor={formatoNumero(p.vulnerables_critico_alto)} nota="en riesgo crítico o alto" />
                <Kpi etiqueta="Menores de 5 años" valor={formatoNumero(p.menores_cinco_critico_alto)} nota="en riesgo crítico o alto" />
                <Kpi etiqueta="Adultos mayores" valor={formatoNumero(p.adultos_mayores_critico_alto)} nota="en riesgo crítico o alto" />
                <Kpi etiqueta="Personas con discapacidad" valor={formatoNumero(p.discapacidad_critico_alto)} nota="en riesgo crítico o alto" />
                <Kpi etiqueta="Personas protegidas por el plan" valor={formatoNumero(p.personas_protegidas)} />
                <Kpi etiqueta="Vulnerables protegidas" valor={formatoNumero(p.vulnerables_protegidos)} />
              </ul>
            ) : <p className="vista-nota">{NOTA_ANTIGUA}</p>}
            <p className="vista-nota">Solo totales por zona; no se muestran datos de hogares.</p>
            {onVerInmuebles && (
              <button type="button" className="boton" onClick={() => onVerInmuebles(z.id_zona)}>Ver inmuebles de esta zona</button>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
