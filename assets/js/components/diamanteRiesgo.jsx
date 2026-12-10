// Diamante de riesgo: cuatro rombos (arriba amenaza, izquierda vulnerabilidad física, derecha social,
// abajo exposición), cada uno pintado según el nivel de su valor (0 a 100) en una escala de 5 pasos.
// Es un SVG puro: ningún dato se inserta como HTML, y el estilo va en clases (ver styles.css).
import { useId } from "react";

// Escala secuencial de la marca (crema -> mostaza -> terracota -> vinotinto) con texto legible por paso.
export const NIVELES_DIAMANTE = [
  { id: "muy baja", nombre: "Muy baja", rango: "0–19", fondo: "#f6edc2", texto: "#3b0f0c" },
  { id: "baja", nombre: "Baja", rango: "20–39", fondo: "#ebd47a", texto: "#3b0f0c" },
  { id: "media", nombre: "Media", rango: "40–59", fondo: "#d4a02e", texto: "#3b0f0c" },
  { id: "alta", nombre: "Alta", rango: "60–79", fondo: "#a8452a", texto: "#ffffff" },
  { id: "muy alta", nombre: "Muy alta", rango: "80–100", fondo: "#5f1e1a", texto: "#ffffff" },
];

// Niveles del puntaje de un inmueble (crítico, alto, medio, bajo) con el color del paso equivalente.
export const NIVELES_RIESGO = [
  { id: "critico", nombre: "Crítico", fondo: NIVELES_DIAMANTE[4].fondo },
  { id: "alto", nombre: "Alto", fondo: NIVELES_DIAMANTE[3].fondo },
  { id: "medio", nombre: "Medio", fondo: NIVELES_DIAMANTE[2].fondo },
  { id: "bajo", nombre: "Bajo", fondo: NIVELES_DIAMANTE[1].fondo },
];

const esNumero = (v) => typeof v === "number" && Number.isFinite(v);

// Paso de la escala para un valor 0..100 (null si no hay dato).
export function pasoDiamante(valor) {
  return esNumero(valor) ? NIVELES_DIAMANTE[Math.min(Math.floor(Math.max(valor, 0) / 20), 4)] : null;
}

// Vértices de cada rombo en un lienzo de 220 x 220; el centro del texto es el centro del rombo.
const ROMBOS = [
  { clave: "amenaza", etiqueta: "AMENAZA", sub: null, nombre: "amenaza", cx: 110, cy: 58, pts: "110,6 162,58 110,110 58,58" },
  { clave: "fisica", etiqueta: "FÍSICA", sub: "Inmueble", nombre: "física", cx: 58, cy: 110, pts: "58,58 110,110 58,162 6,110" },
  { clave: "social", etiqueta: "SOCIAL", sub: "Personas", nombre: "social", cx: 162, cy: 110, pts: "162,58 214,110 162,162 110,110" },
  { clave: "exposicion", etiqueta: "EXPOSICIÓN", sub: null, nombre: "exposición", cx: 110, cy: 162, pts: "110,110 162,162 110,214 58,162" },
];

export function descripcionDiamante(valores) {
  return "Diamante de riesgo: " + ROMBOS.map((r) => {
    const v = valores[r.clave];
    const paso = pasoDiamante(v);
    return `${r.nombre} ${paso ? `${Math.round(v)}, ${paso.id}` : "sin dato"}`;
  }).join("; ");
}

export function DiamanteRiesgo({ amenaza, fisica, social, exposicion, size = "md", titulo }) {
  const idRayado = `rayado-${useId().replace(/:/g, "")}`;
  const valores = { amenaza, fisica, social, exposicion };
  const descripcion = (titulo ? `${titulo}. ` : "") + descripcionDiamante(valores);
  return (
    <svg className={`diamante diamante-${size === "sm" ? "sm" : "md"}`} viewBox="0 0 220 220" role="img" aria-label={descripcion}>
      <defs>
        <pattern id={idRayado} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="8" height="8" className="diamante-rayado-fondo" />
          <line x1="0" y1="0" x2="0" y2="8" className="diamante-rayado-linea" />
        </pattern>
      </defs>
      {ROMBOS.map((r) => {
        const v = valores[r.clave];
        const paso = pasoDiamante(v);
        const color = paso ? paso.texto : "#3b0f0c";
        const y0 = r.sub ? r.cy - 14 : r.cy - 10; // las líneas de texto se centran en el rombo
        return (
          <g key={r.clave}>
            <polygon points={r.pts} className="diamante-rombo" fill={paso ? paso.fondo : `url(#${idRayado})`} />
            <text x={r.cx} y={y0} textAnchor="middle" className="diamante-etiqueta" fill={color}>{r.etiqueta}</text>
            {r.sub && <text x={r.cx} y={y0 + 13} textAnchor="middle" className="diamante-sub" fill={color}>{r.sub}</text>}
            <text x={r.cx} y={y0 + (r.sub ? 32 : 26)} textAnchor="middle"
              className={paso ? "diamante-valor" : "diamante-sindato"} fill={color}>
              {paso ? Math.round(v) : "sin dato"}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
