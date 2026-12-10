// Filtros de los eventos históricos: tipos (agrupados por familia) y rango de años.
export function FiltrosEventos({ grupos, anios, filtro, visibles, total, onChange }) {
  function alternar(tipo, marcado) {
    const tipos = new Set(filtro.tipos);
    if (marcado) tipos.add(tipo);
    else tipos.delete(tipo);
    onChange({ ...filtro, tipos });
  }
  const todos = grupos.flatMap((g) => g.tipos);
  const marcarTodos = (marcar) => onChange({ ...filtro, tipos: new Set(marcar ? todos : []) });
  // Si un extremo pasa al otro, el otro lo sigue: el rango nunca queda al revés.
  const desde = (v) => onChange({ ...filtro, desde: Number(v), hasta: Math.max(filtro.hasta, Number(v)) });
  const hasta = (v) => onChange({ ...filtro, hasta: Number(v), desde: Math.min(filtro.desde, Number(v)) });

  return (
    <fieldset className="mapa-filtros">
      <legend className="solo-lector">Filtrar eventos</legend>
      <div className="mapa-filtros-botones">
        <button type="button" className="boton" onClick={() => marcarTodos(true)}>Todos</button>
        <button type="button" className="boton" onClick={() => marcarTodos(false)}>Ninguno</button>
      </div>
      <div className="mapa-filtros-tipos">
        {grupos.map((g) => (
          <div key={g.id} className="mapa-filtros-grupo">
            <strong>{g.nombre}</strong>
            {g.tipos.map((t) => (
              <label key={t}>
                <input type="checkbox" checked={filtro.tipos.has(t)} onChange={(e) => alternar(t, e.target.checked)} />
                {t}
              </label>
            ))}
          </div>
        ))}
      </div>
      {anios && (
        <div className="mapa-filtros-anios">
          <label>
            Año desde
            <select value={filtro.desde} onChange={(e) => desde(e.target.value)}>
              {anios.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
          <label>
            Año hasta
            <select value={filtro.hasta} onChange={(e) => hasta(e.target.value)}>
              {anios.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </label>
        </div>
      )}
      <p className="mapa-filtros-conteo" role="status" aria-live="polite">
        {visibles} de {total} eventos visibles
      </p>
    </fieldset>
  );
}
