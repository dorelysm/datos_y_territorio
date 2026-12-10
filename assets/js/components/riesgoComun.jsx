// Niveles del puntaje de riesgo de un inmueble (crítico, alto, medio, bajo): nombre y colores compartidos
// por la lista priorizada, la ficha y el plan. El color acompaña siempre al texto del nivel.
import { NIVELES_DIAMANTE } from "./diamanteRiesgo.jsx";

const sinTilde = (t) => String(t ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

const PASO = { critico: 4, alto: 3, medio: 2, bajo: 1 };

export const nombreRiesgo = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");

// Colores de la insignia de un nivel; null si no hay nivel conocido.
export function coloresRiesgo(nivel) {
  const paso = NIVELES_DIAMANTE[PASO[sinTilde(nivel)]];
  return paso ? { background: paso.fondo, color: paso.texto } : null;
}

export const formatoCOP = (n) => (n === null || n === undefined ? "Sin dato"
  : new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(n));
export const formatoNumero = (n) => (n === null || n === undefined ? "Sin dato" : new Intl.NumberFormat("es-CO").format(n));


export function InsigniaNivel({ nivel }) {
  const colores = coloresRiesgo(nivel);
  return <span className="insignia-nivel" style={colores ?? undefined}>{nombreRiesgo(nivel)}</span>;
}
