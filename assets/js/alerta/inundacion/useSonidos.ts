// Sistema de sonido: efectos cortos con el motor de SoundCheck (React Bits)
// y sonidos continuos con Web Audio API. Sin archivos externos.
import { useCallback, useEffect, useMemo, useRef } from "react";
// @ts-ignore: componente de React Bits en JavaScript
import { playSound, setSoundMuted } from "../../components/sounds/react-bits-sound.js";
import check from "../../components/sounds/check.js";
import { pop } from "../audioIncendio.js";
import type { SonidoEscena } from "./datos.ts";

function crearMotor() {
  const ctx = new AudioContext();
  const salida = ctx.createGain();
  salida.connect(ctx.destination);

  const ruido = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
  const datos = ruido.getChannelData(0);
  for (let i = 0; i < datos.length; i += 1) datos[i] = Math.random() * 2 - 1;

  // Ruido en bucle que pasa por un filtro: base de la lluvia y del agua.
  function ruidoFiltrado(tipo: BiquadFilterType, frecuencia: number) {
    const fuente = ctx.createBufferSource();
    fuente.buffer = ruido;
    fuente.loop = true;
    const filtro = ctx.createBiquadFilter();
    filtro.type = tipo;
    filtro.frequency.value = frecuencia;
    const volumen = ctx.createGain();
    volumen.gain.value = 0;
    fuente.connect(filtro).connect(volumen).connect(salida);
    fuente.start();
    return { filtro, volumen };
  }

  const lluvia = ruidoFiltrado("lowpass", 1200);
  const agua = ruidoFiltrado("bandpass", 800);

  // Sirena: diente de sierra que barre de 600 a 1200 Hz cada 0,6 s.
  const sirena = ctx.createOscillator();
  sirena.type = "sawtooth";
  sirena.frequency.value = 900;
  const barrido = ctx.createOscillator();
  barrido.type = "sawtooth";
  barrido.frequency.value = 1 / 0.6;
  const amplitud = ctx.createGain();
  amplitud.gain.value = 300;
  barrido.connect(amplitud).connect(sirena.frequency);
  const volumenSirena = ctx.createGain();
  volumenSirena.gain.value = 0;
  sirena.connect(volumenSirena).connect(salida);
  sirena.start();
  barrido.start();

  const fundir = (nodo: GainNode, valor: number, segundos: number) =>
    nodo.gain.setTargetAtTime(valor, ctx.currentTime, segundos / 3);

  // Nota senoidal corta con entrada y salida suaves.
  function nota(frecuencia: number, duracion: number, volumen: number, ataque: number) {
    const osc = ctx.createOscillator();
    osc.frequency.value = frecuencia;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, ctx.currentTime);
    g.gain.linearRampToValueAtTime(volumen, ctx.currentTime + ataque);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + duracion);
    osc.connect(g).connect(salida);
    osc.start();
    osc.stop(ctx.currentTime + duracion);
    osc.onended = () => g.disconnect();
  }

  return {
    ctx,
    lluvia: (v: number) => fundir(lluvia.volumen, v * 0.3, 1),
    sirena: (v: number) => fundir(volumenSirena, v * 0.09, v ? 0.4 : 1.5),
    agua: (activa: boolean) => fundir(agua.volumen, activa ? 0.35 : 0, 0.8),
    // El tono del agua baja de 800 a 300 Hz mientras sube.
    nivelAgua: (nivel: number) =>
      agua.filtro.frequency.setTargetAtTime(800 - 500 * Math.min(1, nivel / 0.7), ctx.currentTime, 0.1),
    burbuja: () => nota(300 + Math.random() * 400, 0.12, 0.12, 0.01),
    calma: () => [261.63, 392].forEach((f) => nota(f, 4, 0.12, 0.8)),
    silenciar: (si: boolean) => fundir(salida, si ? 0 : 1, 0.1),
    cerrar: () => {
      sirena.stop();
      barrido.stop();
      void ctx.close();
    },
  };
}

export function useSonidos(silencio: boolean) {
  const motor = useRef<ReturnType<typeof crearMotor> | null>(null);
  const burbujeo = useRef<number | undefined>(undefined);

  const detenerBurbujas = useCallback(() => window.clearInterval(burbujeo.current), []);

  useEffect(() => {
    motor.current?.silenciar(silencio);
    setSoundMuted(silencio);
  }, [silencio]);

  // Al desmontar se paran osciladores y temporizadores.
  useEffect(() => () => {
    detenerBurbujas();
    motor.current?.cerrar();
    motor.current = null;
    setSoundMuted(false);
  }, [detenerBurbujas]);

  return useMemo(() => ({
    /** Debe llamarse desde un clic: el navegador bloquea el audio automático. */
    iniciar() {
      motor.current ??= crearMotor();
      void motor.current.ctx.resume();
    },
    pausar: (si: boolean) => void (si ? motor.current?.ctx.suspend() : motor.current?.ctx.resume()),
    /** Ajusta los sonidos continuos al entrar en una escena. */
    escena(sonido: SonidoEscena) {
      const m = motor.current;
      if (!m) return;
      m.lluvia(sonido.lluvia ?? 0);
      m.sirena(sonido.sirena ?? 0);
      m.agua(Boolean(sonido.agua));
      if (sonido.pop) void playSound(pop);
      if (sonido.calma) {
        m.calma();
        void playSound(check);
      }
    },
    burbujas(activas: boolean) {
      detenerBurbujas();
      if (activas) burbujeo.current = window.setInterval(() => motor.current?.burbuja(), 220);
    },
    nivelAgua: (nivel: number) => motor.current?.nivelAgua(nivel),
    clic: () => void playSound(pop),
  }), [detenerBurbujas]);
}
