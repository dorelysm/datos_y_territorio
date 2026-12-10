// Plan e indicadores (analista y administrador): meta de reducción de inmuebles críticos, personas protegidas,
// costos, sensibilidad al supuesto de la obra, prioridad por zona y grupos del plan. Solo agregados.
import { useEffect, useMemo, useState } from "react";
import { obtenerPlan, obtenerResumenPlan } from "../services/api.js";
import { nombreTipo, texto } from "./mapaComun.js";
import { formatoCOP, formatoNumero } from "./riesgoComun.jsx";

const MENSAJE_409 = "El plan se está recalculando o aún no se ha calculado.";
const pct = (n) => (n === null || n === undefined ? "Sin dato" : `${String(n).replace(".", ",")} %`);
const factor = (f) => Object.entries(f ?? {}).map(([k, v]) => `${nombreTipo(k).toLowerCase()} × ${String(v).replace(".", ",")}`).join(", ");

function Kpi({ etiqueta, valor, nota }) {
  return (
    <li className="kpi">
      <span className="kpi-etiqueta">{etiqueta}</span>
      <strong className="kpi-valor">{valor}</strong>
      {nota && <span className="kpi-nota">{nota}</span>}
    </li>
  );
}

function TablaDesplazable({ etiqueta, titulo, children }) {
  return (
    <div className="vista-scroll" tabIndex={0} role="region" aria-label={etiqueta}>
      <table className="vista-tabla">
        <caption className="usuarios-oculto">{titulo}</caption>
        {children}
      </table>
    </div>
  );
}

export function VistaPlan() {
  const [datos, setDatos] = useState(null); // { resumen, plan }
  const [estado, setEstado] = useState("cargando"); // cargando | listo | pendiente | error
  const [error, setError] = useState("");

  useEffect(() => {
    const control = new AbortController();
    Promise.all([obtenerResumenPlan(control.signal), obtenerPlan(control.signal)])
      .then(([resumen, plan]) => {
        setDatos({ resumen, plan });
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

  const medidasPorZona = useMemo(() => {
    const mapa = new Map();
    for (const f of datos?.plan ?? []) mapa.set(f.id_zona, [...(mapa.get(f.id_zona) ?? []), f.medida]);
    return mapa;
  }, [datos]);

  if (estado === "cargando") return <div className="vista"><p role="status">Cargando el plan…</p></div>;
  if (estado === "pendiente") return <div className="vista"><p className="vista-tarjeta" role="status">{MENSAJE_409}</p></div>;
  if (estado === "error") return <div className="vista"><p className="vista-tarjeta vista-error" role="alert">{error || "No se pudo cargar el plan."}</p></div>;

  const { resumen: r, plan } = datos;
  const t = r.totales ?? {};
  const s = r.sensibilidad_obra;
  const v = r.indicadores_vulnerables;

  return (
    <div className="vista">
      <section className="vista-tarjeta" aria-labelledby="plan-titulo">
        <h2 id="plan-titulo">Plan de prevención e indicadores</h2>
        <p className="vista-nota">
          La meta es una estimación: depende de los supuestos de la obra (ver la sensibilidad y los supuestos al final).
        </p>
        <ul className="kpis" aria-label="Indicadores del plan">
          <Kpi etiqueta="Inmuebles críticos" valor={`${formatoNumero(t.criticos_antes)} → ${formatoNumero(t.criticos_despues)}`}
            nota={`antes → después del plan (reducción de ${pct(t.reduccion_pct)})`} />
          <Kpi etiqueta="Inmuebles que bajan de nivel" valor={formatoNumero(t.inmuebles_bajan_de_nivel)} />
          <Kpi etiqueta="Personas protegidas" valor={formatoNumero(t.personas_protegidas)}
            nota="en inmuebles que dejan de ser críticos o altos" />
          <Kpi etiqueta="Personas vulnerables protegidas" valor={formatoNumero(t.vulnerables_protegidos)}
            nota={v ? `${formatoNumero(v.vulnerables_sin_proteger)} vulnerables en riesgo crítico o alto sin proteger` : undefined} />
          <Kpi etiqueta="Costo total" valor={formatoCOP(t.costo_total)} nota="valores de referencia, sin suelo ni diseño" />
          <Kpi etiqueta="Costo por persona protegida" valor={formatoCOP(t.costo_por_persona_protegida)} />
        </ul>
      </section>

      {s && (
        <section className="vista-tarjeta" aria-labelledby="plan-sens">
          <h3 id="plan-sens">Sensibilidad al supuesto de la obra</h3>
          <p className="vista-nota">{s.nota}</p>
          <TablaDesplazable etiqueta="Tabla de sensibilidad" titulo="Resultados con dos supuestos de eficacia de la obra">
            <thead>
              <tr>
                <th scope="col">Escenario</th>
                <th scope="col">Factores de obra</th>
                <th scope="col" className="num">Críticos después</th>
                <th scope="col" className="num">Personas protegidas</th>
                <th scope="col" className="num">Vulnerables protegidos</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Base (más optimista)</th>
                <td>{factor(s.factores_base)}</td>
                <td className="num">{formatoNumero(s.base?.criticos_despues)}</td>
                <td className="num">{formatoNumero(s.base?.personas_protegidas)}</td>
                <td className="num">{formatoNumero(t.vulnerables_protegidos)}</td>
              </tr>
              <tr>
                <th scope="row">Alterno (menos optimista)</th>
                <td>{factor(s.factores_alternos)}</td>
                <td className="num">{formatoNumero(s.alterno?.criticos_despues)}</td>
                <td className="num">{formatoNumero(s.alterno?.personas_protegidas)}</td>
                <td className="num">{formatoNumero(s.alterno?.vulnerables_protegidos)}</td>
              </tr>
            </tbody>
          </TablaDesplazable>
        </section>
      )}

      <section className="vista-tarjeta" aria-labelledby="plan-zonas">
        <h3 id="plan-zonas">Prioridad por zona</h3>
        <TablaDesplazable etiqueta="Tabla de prioridad por zona" titulo="Zonas en orden de prioridad del plan">
          <thead>
            <tr>
              <th scope="col" className="num">Orden</th>
              <th scope="col">Zona</th>
              <th scope="col">Amenaza</th>
              <th scope="col" className="num">Prioridad</th>
              <th scope="col">Medidas</th>
              <th scope="col" className="num">Críticos antes</th>
              <th scope="col" className="num">Críticos después</th>
              <th scope="col" className="num">Costo</th>
              <th scope="col">Alerta de costo</th>
            </tr>
          </thead>
          <tbody>
            {(r.zonas ?? []).map((z) => (
              <tr key={z.id_zona}>
                <td className="num">{z.posicion}</td>
                <th scope="row" className="sin-corte">{z.id_zona}</th>
                <td>{nombreTipo(z.tipo_amenaza)}</td>
                <td className="num">{formatoNumero(z.prioridad)}</td>
                <td>{(medidasPorZona.get(z.id_zona) ?? []).join(", ") || "—"}</td>
                <td className="num">{formatoNumero(z.criticos_antes)}</td>
                <td className="num">{formatoNumero(z.criticos_despues)}</td>
                <td className="num">{formatoCOP(z.costo)}</td>
                <td>{z.alerta_costo ? <span className="alerta-costo"><span aria-hidden="true">⚠ </span>{z.alerta_costo}</span> : "—"}</td>
              </tr>
            ))}
          </tbody>
        </TablaDesplazable>
      </section>

      <section className="vista-tarjeta" aria-labelledby="plan-grupos">
        <h3 id="plan-grupos">Grupos del plan (zona y medida)</h3>
        <TablaDesplazable etiqueta="Tabla de grupos del plan" titulo="Grupos del plan por zona y medida">
          <thead>
            <tr>
              <th scope="col" className="num">Orden</th>
              <th scope="col">Zona</th>
              <th scope="col">Medida</th>
              <th scope="col">Regla</th>
              <th scope="col" className="num">Inmuebles</th>
              <th scope="col" className="num">Personas</th>
              <th scope="col" className="num">Vulnerables</th>
              <th scope="col" className="num">Críticos antes</th>
              <th scope="col" className="num">Críticos después</th>
              <th scope="col" className="num">Costo</th>
            </tr>
          </thead>
          <tbody>
            {plan.map((f) => (
              <tr key={f.orden}>
                <td className="num">{f.orden}</td>
                <th scope="row">{texto(f.id_zona)}</th>
                <td>{texto(f.medida)}</td>
                <td className="celda-larga">{texto(f.regla)}</td>
                <td className="num">{formatoNumero(f.inmuebles)}</td>
                <td className="num">{formatoNumero(f.personas)}</td>
                <td className="num">{formatoNumero(f.personas_vulnerables)}</td>
                <td className="num">{formatoNumero(f.criticos_antes)}</td>
                <td className="num">{formatoNumero(f.criticos_despues)}</td>
                <td className="num">{formatoCOP(f.costo_estimado)}</td>
              </tr>
            ))}
          </tbody>
        </TablaDesplazable>
      </section>

      <section className="vista-tarjeta" aria-labelledby="plan-supuestos">
        <h3 id="plan-supuestos">Supuestos</h3>
        <ul className="plan-supuestos">
          {(r.supuestos ?? []).map((x) => <li key={x}>{x}</li>)}
        </ul>
      </section>
    </div>
  );
}
