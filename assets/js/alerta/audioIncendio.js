// Sonidos continuos del storyboard (fuego y sirena) con Web Audio API, sin archivos.
// Los efectos cortos usan el motor de SoundCheck (React Bits).

export function crearAudio() {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const salida = ctx.createGain();
  salida.connect(ctx.destination);

  // ===== Ambiente de fuego: ruido grave con chasquidos =====
  const muestras = ctx.sampleRate * 3;
  const buffer = ctx.createBuffer(1, muestras, ctx.sampleRate);
  const datos = buffer.getChannelData(0);
  let chasquido = 0;
  for (let i = 0; i < muestras; i += 1) {
    if (Math.random() < 0.00025) chasquido = 1;
    chasquido *= 0.992;
    datos[i] = (Math.random() * 2 - 1) * (0.25 + chasquido * 0.75);
  }
  const ruido = ctx.createBufferSource();
  ruido.buffer = buffer;
  ruido.loop = true;
  const filtro = ctx.createBiquadFilter();
  filtro.type = "lowpass";
  filtro.frequency.value = 1400;
  const ambiente = ctx.createGain();
  ambiente.gain.value = 0;
  ruido.connect(filtro).connect(ambiente).connect(salida);
  ruido.start();

  // ===== Sirena: diente de sierra que barre de 600 a 1200 Hz cada 0,6 s =====
  const oscilador = ctx.createOscillator();
  oscilador.type = "sawtooth";
  oscilador.frequency.value = 900;
  const barrido = ctx.createOscillator();
  barrido.type = "sawtooth";
  barrido.frequency.value = 1 / 0.6;
  const amplitud = ctx.createGain();
  amplitud.gain.value = 300;
  barrido.connect(amplitud).connect(oscilador.frequency);
  const sirena = ctx.createGain();
  sirena.gain.value = 0;
  oscilador.connect(sirena).connect(salida);
  oscilador.start();
  barrido.start();

  // Sube o baja el volumen poco a poco (fade).
  const fundir = (nodo, valor, segundos) => nodo.gain.setTargetAtTime(valor, ctx.currentTime, segundos / 3);

  return {
    ambiente: (volumen) => fundir(ambiente, volumen, 1),
    sirena: (encendida) => fundir(sirena, encendida ? 0.09 : 0, encendida ? 0.4 : 1.2),
    silenciar: (si) => fundir(salida, si ? 0 : 1, 0.1),
    pausar: () => ctx.suspend(),
    reanudar: () => ctx.resume(),
    cerrar: () => ctx.close(),
  };
}

// Efecto "pop" para la aparición del ave.
export const pop = {
  duration: 0.18,
  loudness: -16,
  layers: [
    { type: "tone", freq: { from: 220, to: 720, time: 0.07 }, gain: 0, env: { attack: 0.002, decay: 0.12 } },
  ],
};
