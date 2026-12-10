// Leyenda flotante sobre el mapa: solo muestra las capas que están activas y se puede plegar.
import { DiamanteRiesgo, NIVELES_DIAMANTE } from "./diamanteRiesgo.jsx";
import {
  CAPA_CAUCES, CAPA_CONCENTRACION, CAPA_EVENTOS, CAPA_INMUEBLES, CAPA_ZONAS,
  COLOR_ESTADO, COLOR_ESTADO_OTRO, COLOR_FAMILIA, COLOR_NIVEL, COLOR_NIVEL_OTRO, COLOR_TIPO, nombreTipo,
} from "./mapaComun.js";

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
