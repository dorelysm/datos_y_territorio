// Datos editables de la secuencia de inundación.

export const barrios = {
  "la-playa": { nombre: "La Playa", nota: "[DESCRIPCIÓN DEL RIESGO – completar]" },
  "las-flores": { nombre: "Las Flores", nota: "[DESCRIPCIÓN DEL RIESGO – completar]" },
  rebolo: { nombre: "Rebolo", nota: "[DESCRIPCIÓN DEL RIESGO – completar]" },
  "barrio-abajo": { nombre: "Barrio Abajo", nota: "[DESCRIPCIÓN DEL RIESGO – completar]" },
};

export type BarrioId = keyof typeof barrios;
export type Respuesta = "si" | "no" | "nino";

export interface SonidoEscena {
  /** Volumen de la lluvia, de 0 a 1. */
  lluvia?: number;
  /** Volumen de la sirena, de 0 a 1. */
  sirena?: number;
  agua?: boolean;
  burbujas?: boolean;
  pop?: boolean;
  calma?: boolean;
}

export interface Escena {
  id: "contexto" | "teru" | "alerta" | "inundacion" | "consulta" | "plan";
  duracion: number;
  sonido: SonidoEscena;
  /** La secuencia no avanza de esta escena hasta que el usuario responde. */
  esperaInteraccion: boolean;
}

// ===== Línea de tiempo (26 s) =====
export const LINEA_DE_TIEMPO: Escena[] = [
  { id: "contexto", duracion: 4, sonido: { lluvia: 0.35 }, esperaInteraccion: false },
  { id: "teru", duracion: 3, sonido: { lluvia: 0.75, pop: true }, esperaInteraccion: false },
  { id: "alerta", duracion: 4, sonido: { lluvia: 0.6, sirena: 1, agua: true }, esperaInteraccion: false },
  { id: "inundacion", duracion: 6, sonido: { lluvia: 0.5, sirena: 1, agua: true, burbujas: true }, esperaInteraccion: true },
  { id: "consulta", duracion: 4, sonido: { lluvia: 0.3, sirena: 0.3, burbujas: true }, esperaInteraccion: false },
  { id: "plan", duracion: 5, sonido: { calma: true }, esperaInteraccion: false },
];

/** Segundo en que empieza cada escena. */
export const INICIOS = LINEA_DE_TIEMPO.map((_, i) =>
  LINEA_DE_TIEMPO.slice(0, i).reduce((total, e) => total + e.duracion, 0));

export const DURACION_TOTAL = LINEA_DE_TIEMPO.reduce((total, e) => total + e.duracion, 0);

// Altura del agua (0 a 1) en distintos segundos de la secuencia.
export const AGUA_SEGUNDOS = [0, 7, 10.5, 11, 16, 21, 25, 26];
export const AGUA_NIVELES = [0, 0, 0.2, 0.2, 0.7, 0.7, 0.1, 0.1];

export const COLORES = {
  granate: "#7A1F1F",
  mostaza: "#C8962B",
  amarillo: "#FBE38E",
  arena: "#D9B860",
  alerta: "#C62828",
  agua: "#2F6F9F",
  espuma: "#BFE3F2",
};
