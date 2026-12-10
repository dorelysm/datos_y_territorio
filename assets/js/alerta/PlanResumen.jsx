// Cierre de las simulaciones: las primeras recomendaciones del resultado de la
// consulta y un botón que lleva a la lista completa en la vista ciudadana.
export function PlanResumen({ recomendaciones = [], onVerPlan, maximo = 3 }) {
  const lista = recomendaciones.slice(0, maximo);
  return (
    <div className="flex flex-col items-center gap-3 text-left">
      <h2 className="text-center text-2xl leading-tight md:text-3xl">Qué hacer</h2>
      {lista.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 font-texto text-sm normal-case md:text-base">
          {lista.map((r, n) => <li key={n}>{r}</li>)}
        </ul>
      ) : (
        <p className="font-texto text-sm normal-case md:text-base">En emergencia llama al 123.</p>
      )}
      {onVerPlan && (
        <button
          type="button"
          onClick={onVerPlan}
          className="cursor-pointer rounded-full border-4 px-5 py-2 text-base uppercase tracking-wider md:text-lg"
          style={{ background: "#7A1F1F", borderColor: "#C8962B", color: "#FBE38E" }}
        >
          Ver todas las recomendaciones
        </button>
      )}
    </div>
  );
}
