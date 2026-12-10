// Alternativas en texto del mapa: tabla de zonas (con inmuebles y eventos) y tabla de eventos visibles.
import { nombreNivel, nombreTipo, texto } from "./mapaComun.js";

// Una fila por zona y nivel (así vienen las capas), con el número de inmuebles que cae en cada una.
export function resumenZonas(zonas, inmuebles, eventosPorZona) {
  const conteo = new Map();
  for (const f of inmuebles?.features ?? []) {
    const clave = `${f.properties.id_zona}|${f.properties.nivel_amenaza ?? ""}|${f.properties.tipo_amenaza ?? ""}`;
    conteo.set(clave, (conteo.get(clave) ?? 0) + 1);
  }
  const vistas = new Set();
  return (zonas?.features ?? []).map(({ properties: p }) => {
    const primera = !vistas.has(p.id_zona);
    vistas.add(p.id_zona);
    return {
      ...p,
      inmuebles: inmuebles ? (conteo.get(`${p.id_zona}|${p.nivel_amenaza ?? ""}|${p.tipo_amenaza ?? ""}`) ?? 0) : null,
      // Los eventos se cuentan por zona (no por nivel): se muestran en la primera fila de cada zona.
      eventos: eventosPorZona ? (primera ? (eventosPorZona.get(p.id_zona) ?? 0) : "—") : null,
    };
  });
}

export function TablaZonas({ filas, conEventos }) {
  return (
    <details className="mapa-tabla">
      <summary>Ver las zonas como tabla</summary>
      <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de zonas de amenaza">
        <table>
          <caption>
            Zonas de amenaza, inmuebles en cada una y eventos históricos por zona
            {conEventos && " (los eventos se cuentan una vez por zona, en su primera fila)"}
          </caption>
          <thead>
            <tr>
              <th scope="col">Zona</th>
              <th scope="col">Nombre</th>
              <th scope="col">Tipo de amenaza</th>
              <th scope="col">Nivel</th>
              <th scope="col">Inmuebles</th>
              {conEventos && <th scope="col">Eventos (filtro actual)</th>}
            </tr>
          </thead>
          <tbody>
            {filas.map((f, n) => (
              <tr key={n}>
                <th scope="row">{texto(f.id_zona)}</th>
                <td>{texto(f.nombre_zona)}</td>
                <td>{nombreTipo(f.tipo_amenaza)}</td>
                <td>{nombreNivel(f.nivel_amenaza)}</td>
                <td>{f.inmuebles === null ? "Sin dato" : f.inmuebles}</td>
                {conEventos && <td>{f.eventos}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function TablaEventos({ eventos }) {
  return (
    <details className="mapa-tabla">
      <summary>Ver los eventos visibles como tabla</summary>
      <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de eventos visibles">
        <table>
          <caption>Eventos históricos que cumplen el filtro actual, del más reciente al más antiguo</caption>
          <thead>
            <tr>
              <th scope="col">Fecha</th>
              <th scope="col">Tipo</th>
              <th scope="col">Zona</th>
              <th scope="col">Barrio</th>
              <th scope="col">Viviendas afectadas</th>
              <th scope="col">Personas afectadas</th>
            </tr>
          </thead>
          <tbody>
            {eventos.map((e) => (
              <tr key={e.properties.id_evento}>
                <th scope="row">{texto(e.properties.fecha)}</th>
                <td>{texto(e.properties.tipo_evento)}</td>
                <td>{texto(e.properties.id_zona)}</td>
                <td>{texto(e.properties.barrio)}</td>
                <td>{texto(e.properties.viviendas_afectadas)}</td>
                <td>{texto(e.properties.personas_afectadas)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
