// Leyenda flotante sobre el mapa: solo muestra las capas que están activas y se puede plegar.
import { useEffect, useState } from "react";
import { DiamanteRiesgo, NIVELES_DIAMANTE } from "./diamanteRiesgo.jsx";
import { formatoNumero } from "./riesgoComun.jsx";
import { obtenerModeloRiesgo } from "../services/api.js";
import {
  CAPA_CAUCES, CAPA_CONCENTRACION, CAPA_EVENTOS, CAPA_INMUEBLES, CAPA_ZONAS,
  COLOR_ESTADO, COLOR_ESTADO_OTRO, COLOR_FAMILIA, COLOR_NIVEL, COLOR_NIVEL_OTRO, COLOR_TIPO, nombreTipo,
} from "./mapaComun.js";

// Fórmulas del modelo (pipeline/modelo.py). Los pesos w1/w2 y los umbrales vigentes se piden al abrir.
function Formula({ children }) {
  return <p className="leyenda-formula"><code>{children}</code></p>;
}

function VerFormulas() {
  const [abierta, setAbierta] = useState(false);
  const [modelo, setModelo] = useState(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!abierta || modelo) return undefined;
    const control = new AbortController();
    obtenerModeloRiesgo(control.signal).then(setModelo).catch((e) => {
      if (e?.name !== "AbortError") setError(true);
    });
    return () => control.abort();
  }, [abierta, modelo]);

  const w1 = modelo?.pesos?.w1;
  const w2 = modelo?.pesos?.w2;
  const u = modelo?.umbrales;
  const num = (v, dec = 2) => (v === null || v === undefined ? "…" : formatoNumero(Number(v).toFixed(dec)));

  return (
    <details className="leyenda-formulas" onToggle={(e) => setAbierta(e.currentTarget.open)}>
      <summary>Ver fórmulas</summary>
      <p className="leyenda-diamante-nota">Cada componente se calcula de 0 a 1 y el puntaje queda de 0 a 100.</p>

      <h4>Puntaje de riesgo</h4>
      <Formula>R = 100 × A × (w1 × VF + w2 × VS) × E</Formula>
      <p className="leyenda-diamante-nota">
        Pesos vigentes: w1 = {num(w1, 3)}, w2 = {num(w2, 3)}
        {modelo?.origen_pesos ? ` (${modelo.origen_pesos})` : ""}. Se estiman con una regresión de Poisson no
        negativa sobre los eventos registrados; w2 no baja de 0,3 y w1 + w2 = 1.
      </p>

      <h4>Amenaza (A)</h4>
      <Formula>A = (0,40 × A0 + 0,30 × F + 0,30 × I) / 100</Formula>
      <ul className="leyenda-formula-lista">
        <li>A0: nivel de amenaza del sitio; baja 25, media 60, alta 100.</li>
        <li>F: eventos por año de la zona, escalados de 0 a 100 entre zonas del mismo tipo de amenaza.</li>
        <li>I = 0,5 × media + 0,5 × máximo de la intensidad de los eventos de la zona; la intensidad de un
          evento es 100 × (viviendas afectadas + destruidas + personas afectadas + heridas) / 4, cada una como
          proporción del total de la zona.</li>
      </ul>

      <h4>Vulnerabilidad física (VF)</h4>
      <Formula>VF = 0,25 × material + 0,25 × estado + 0,15 × ocupación + 0,15 × eventos + 0,10 × protección + 0,10 × nueva</Formula>
      <ul className="leyenda-formula-lista">
        <li>Material: concreto o bloque 0, mixto 0,5, bahareque 0,7, madera 0,8, recuperado 1.</li>
        <li>Estado: bueno 0, regular 0,5, malo 1. Ocupación: formal 0, informal 1.</li>
        <li>Eventos = min(eventos previos, 4) / 4.</li>
        <li>Protección: 1 si falta el alcantarillado (inundación) o el muro de contención (deslizamiento).</li>
        <li>Nueva: 1 si es construcción nueva sin visita técnica.</li>
        <li>Un dato desconocido toma un valor intermedio y queda marcado.</li>
      </ul>

      <h4>Vulnerabilidad social (VS)</h4>
      <Formula>VS hogar = Σ peso × (indicador − 1) / 4</Formula>
      <ul className="leyenda-formula-lista">
        <li>Demografía (50 %): proporción de menores de 5 años, adultos mayores y personas con discapacidad,
          en clases 0 % → 1, hasta 5 % → 2, hasta 10 % → 3, hasta 20 % → 4, más de 20 % → 5.</li>
        <li>SISBÉN (35 %): A 5, B 4, C 3, D 1.</li>
        <li>Tenencia (15 %): propia 1, arriendo o familiar 3, posesión sin título 5.</li>
        <li>Si falta un indicador, los pesos de los demás se reparten. VS del inmueble = promedio de sus hogares
          ponderado por personas.</li>
      </ul>

      <h4>Exposición (E)</h4>
      <Formula>E = 0,4 + 0,6 × min(personas, 8) / 8</Formula>
      <p className="leyenda-diamante-nota">Sin habitantes, E = 0; si es comercio, mixto o institucional, E = 0,2.</p>

      <h4>Niveles</h4>
      <p className="leyenda-diamante-nota">
        Crítico ≥ {num(u?.critico, 1)}, alto ≥ {num(u?.alto, 1)}, medio ≥ {num(u?.medio, 1)}, bajo por debajo
        {modelo?.origen_umbrales ? ` (${modelo.origen_umbrales})` : ""}.
      </p>
      {error && <p className="leyenda-diamante-nota" role="status">No se pudieron cargar los valores vigentes.</p>}
    </details>
  );
}

// Explicación plegable del diamante de riesgo (con la capa de zonas: el diamante es el promedio de cada zona).
function ComoLeerDiamante() {
  return (
    <details className="leyenda-diamante">
      <summary>Cómo leer el diamante</summary>
      <div className="leyenda-diamante-cuerpo">
        <DiamanteRiesgo size="sm" amenaza={72} fisica={45} social={25} exposicion={90} titulo="Ejemplo" />
        <div>
          <p className="leyenda-diamante-nota">
            Arriba, amenaza; a la izquierda, vulnerabilidad física del inmueble; a la derecha, vulnerabilidad social
            de las personas; abajo, exposición. Cada rombo muestra su valor de 0 a 100.
          </p>
          <ul>
            {NIVELES_DIAMANTE.map((n) => (
              <li key={n.id}><span className="muestra-nivel" style={{ background: n.fondo }} aria-hidden="true" />{n.nombre} ({n.rango})</li>
            ))}
          </ul>
        </div>
      </div>
      <details className="leyenda-calculo">
        <summary>Cómo se calcula</summary>
        <p className="leyenda-diamante-nota">
          El diamante de una zona es el promedio de sus inmuebles. Cada componente va de 0 a 100:
        </p>
        <dl className="leyenda-calculo-lista">
          <dt>Amenaza</dt>
          <dd>40 % nivel de amenaza del sitio (baja 25, media 60, alta 100), 30 % frecuencia de eventos de la zona
            por año y 30 % intensidad de esos eventos (viviendas y personas afectadas).</dd>
          <dt>Física</dt>
          <dd>Material (25 %), estado estructural (25 %), ocupación informal (15 %), eventos previos en el inmueble
            (15 %), falta de alcantarillado o muro de contención (10 %) y construcción nueva sin visita (10 %).</dd>
          <dt>Social</dt>
          <dd>Por hogar: menores de 5 años, adultos mayores y personas con discapacidad (50 %), grupo SISBÉN (35 %)
            y tenencia de la vivienda (15 %). Se promedia según las personas de cada hogar.</dd>
          <dt>Exposición</dt>
          <dd>Crece con las personas que viven en el inmueble (hasta 8). Sin habitantes vale 0, o 0,2 si es
            comercio o institución.</dd>
        </dl>
        <p className="leyenda-diamante-nota">
          Puntaje de riesgo = amenaza × (peso físico × física + peso social × social) × exposición. Los pesos se
          estiman con los eventos registrados; los niveles crítico, alto, medio y bajo se fijan con la distribución
          de los puntajes. Detalle en docs/modelo.md.
        </p>
        <VerFormulas />
      </details>
    </details>
  );
}

// El estado abierto/cerrado lo lleva el mapa (se cierra solo al abrir un popup).
export function LeyendaMapa({ activas, clases, abierta, onAlternar }) {
  const hay = (nombre) => Boolean(activas[nombre]);
  if (![CAPA_ZONAS, CAPA_CAUCES, CAPA_INMUEBLES, CAPA_EVENTOS, CAPA_CONCENTRACION].some(hay)) return null;

  return (
    <div className="leyenda-flotante">
      <button type="button" className="leyenda-boton" aria-expanded={abierta} aria-controls="leyenda-contenido"
        onClick={onAlternar}>
        Leyenda
      </button>
      {abierta && (
        <div id="leyenda-contenido" className="leyenda-contenido" role="group" aria-label="Leyenda del mapa">
          {hay(CAPA_ZONAS) && (
            <>
              <ul>
                <li className="mapa-leyenda-titulo">Nivel de amenaza (relleno)</li>
                <li><span className="muestra" style={{ background: COLOR_NIVEL.alta }} aria-hidden="true" />Alta</li>
                <li><span className="muestra" style={{ background: COLOR_NIVEL.media }} aria-hidden="true" />Media</li>
                <li><span className="muestra" style={{ background: COLOR_NIVEL.baja }} aria-hidden="true" />Baja</li>
                <li><span className="muestra" style={{ background: COLOR_NIVEL_OTRO }} aria-hidden="true" />Sin dato</li>
              </ul>
              <ul>
                <li className="mapa-leyenda-titulo">Tipo de amenaza (borde)</li>
                <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.inundacion }} aria-hidden="true" />Inundación (continuo)</li>
                <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.deslizamiento, borderTopStyle: "dashed" }} aria-hidden="true" />Deslizamiento (rayas)</li>
                <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.incendio_forestal, borderTopStyle: "dotted" }} aria-hidden="true" />Incendio forestal (puntos)</li>
              </ul>
              <ul>
                <li><ComoLeerDiamante /></li>
              </ul>
            </>
          )}
          {hay(CAPA_CAUCES) && (
            <ul>
              <li className="mapa-leyenda-titulo">Cauces</li>
              <li><span className="muestra linea" style={{ borderTopColor: "#0b5c8e" }} aria-hidden="true" />Cauce</li>
            </ul>
          )}
          {hay(CAPA_INMUEBLES) && (
            <ul>
              <li className="mapa-leyenda-titulo">Inmuebles (estado estructural)</li>
              {["Bueno", "Regular", "Malo"].map((e) => (
                <li key={e}><span className="muestra punto" style={{ background: COLOR_ESTADO[e] }} aria-hidden="true" />{e}</li>
              ))}
              <li><span className="muestra punto" style={{ background: COLOR_ESTADO_OTRO }} aria-hidden="true" />Sin dato</li>
            </ul>
          )}
          {hay(CAPA_EVENTOS) && (
            <ul>
              <li className="mapa-leyenda-titulo">Eventos históricos (círculo hueco con borde grueso)</li>
              {["inundacion", "deslizamiento", "incendio_forestal"].map((id) => (
                <li key={id}>
                  <span className="muestra evento" style={{ borderColor: COLOR_FAMILIA[id] }} aria-hidden="true" />
                  {nombreTipo(id)}
                </li>
              ))}
            </ul>
          )}
          {hay(CAPA_CONCENTRACION) && (
            <ul>
              <li className="mapa-leyenda-titulo">Concentración de eventos por zona (eventos visibles)</li>
              {clases.map((c) => (
                <li key={c.etiqueta}><span className="muestra" style={{ background: c.color }} aria-hidden="true" />{c.etiqueta}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
