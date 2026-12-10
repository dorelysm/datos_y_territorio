// Lista compacta de zonas (ordenada por eventos con el filtro actual); cada una lleva el mapa a esa zona.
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

export function ListaZonas({ zonas, onElegir }) {
  return (
    <ul className="zonas-lista">
      {zonas.map((z) => (
        <li key={z.id}>
          <button type="button" className="zona-boton" onClick={() => onElegir(z.id)}>
            <span className="zona-nombre">{texto(z.nombre)}</span>
            <span className="zona-meta">
              {z.id} · {nombreTipo(z.tipo)} · nivel {nombreNivel(z.nivel).toLowerCase()}
            </span>
            {z.eventos !== null && <span className="zona-eventos">{z.eventos} {z.eventos === 1 ? "evento" : "eventos"}</span>}
          </button>
        </li>
      ))}
    </ul>
  );
}
