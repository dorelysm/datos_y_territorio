// Recetas para el motor de sonido de React Bits (se sintetizan; no hay archivos de audio).
import check from "../components/sounds/check.js";

// Sirena: la frecuencia sube y baja dos veces.
const sirena = {
  duration: 2.4,
  loudness: -18,
  lowpass: 5000,
  layers: [
    {
      type: "tone",
      wave: "sawtooth",
      freq: { points: [[0, 520], [0.6, 960], [1.2, 520], [1.8, 960], [2.4, 520]] },
      gain: -6,
      env: { attack: 0.05, hold: 2.1, decay: 0.25 },
    },
  ],
};

// Retumbo grave para el temblor.
const retumbo = {
  duration: 1.4,
  loudness: -16,
  layers: [
    { type: "noise", color: "brown", gain: 0, filter: { type: "lowpass", freq: 220 }, env: { attack: 0.08, hold: 0.8, decay: 0.45 } },
    { type: "tone", wave: "square", freq: 48, gain: -14, tremolo: { rate: 18, depth: 0.9 }, env: { attack: 0.05, hold: 0.8, decay: 0.45 } },
  ],
};

// Tres pitidos secos al entrar en la zona de riesgo.
const pitidos = {
  duration: 0.75,
  loudness: -18,
  layers: [0, 0.25, 0.5].map((at) => ({
    type: "tone",
    wave: "square",
    freq: 880,
    at,
    gain: -8,
    env: { attack: 0.005, hold: 0.12, decay: 0.04 },
  })),
};

export { sirena, retumbo, pitidos, check };
