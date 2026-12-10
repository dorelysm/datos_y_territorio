// Lista compacta de zonas (ordenada por eventos con el filtro actual); cada una lleva el mapa a esa zona.
import { useState } from "react";
import { DiamanteRiesgo, NIVELES_RIESGO } from "./diamanteRiesgo.jsx";
import { nombreNivel, nombreTipo, texto } from "./mapaComun.js";

const ORDEN_NIVEL = { alta: 3, media: 2, baja: 1 };

// Una entrada por zona: el nivel más alto de sus figuras y los eventos del filtro actual.
export function listarZonas(zonas, eventosPorZona) {
  const porId = new Map();
  for (const { properties: p } of zonas?.features ?? []) {
    const actual = porId.get(p.id_zona);
    if (!actual) porId.set(p.id_zona, { id: p.id_zona, nombre: p.nombre_zona, tipo: p.tipo_amenaza, nivel: p.nivel_amenaza });
    else if ((ORDEN_NIVEL[p.nivel_amenaza] ?? 0) > (ORDEN_NIVEL[actual.nivel] ?? 0)) actual.nivel = p.nivel_amenaza;
  }
  const lista = [...porId.values()].map((z) => ({ ...z, eventos: eventosPorZona ? (eventosPorZona.get(z.id) ?? 0) : null }));
  return lista.sort((a, b) => (b.eventos ?? 0) - (a.eventos ?? 0) || String(a.id).localeCompare(String(b.id)));
}

// `riesgo`: Map id_zona -> medias del modelo (solo analista/administrador); sin él la lista funciona igual.
export function ListaZonas({ zonas, onElegir, riesgo }) {
  const [abierta, setAbierta] = useState(null); // zona cuyo diamante medio se muestra
  const elegir = (id) => {
    setAbierta((previa) => (previa === id ? null : id));
    onElegir(id);
  };
  return (
    <ul className="zonas-lista">
      {zonas.map((z) => {
        const r = riesgo?.get(z.id);
        const mostrar = Boolean(r) && abierta === z.id;
        return (
          <li key={z.id}>
            <button type="button" className="zona-boton" onClick={() => elegir(z.id)}
              aria-expanded={r ? mostrar : undefined} aria-controls={r ? `zona-detalle-${z.id}` : undefined}>
              <span className="zona-nombre">{texto(z.nombre)}</span>
              <span className="zona-meta">
                {z.id} · {nombreTipo(z.tipo)} · nivel {nombreNivel(z.nivel).toLowerCase()}
              </span>
              {z.eventos !== null && <span className="zona-eventos">{z.eventos} {z.eventos === 1 ? "evento" : "eventos"}</span>}
            </button>
            {mostrar && (
              <div id={`zona-detalle-${z.id}`} className="zona-detalle">
                <DiamanteRiesgo size="sm" amenaza={r.amenaza} fisica={r.vuln_fisica} social={r.vuln_social}
                  exposicion={r.exposicion} titulo={`Promedio de la zona ${z.id}`} />
                <div>
                  <p>Puntaje medio: <strong>{Number(r.puntaje).toFixed(1)}</strong> · {r.num_inmuebles} inmuebles</p>
                  <ul className="zona-detalle-niveles">
                    {NIVELES_RIESGO.map((n) => (
                      <li key={n.id}>
                        <span className="muestra-nivel" style={{ background: n.fondo }} aria-hidden="true" />
                        {n.nombre}: <strong>{r.niveles?.[n.id] ?? 0}</strong>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
