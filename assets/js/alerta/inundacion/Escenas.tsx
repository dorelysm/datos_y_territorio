// Las seis escenas y sus piezas.
import { useState, type ReactNode } from "react";
import { motion } from "framer-motion";
// @ts-ignore: componente en JavaScript
import { Edificio } from "../SecuenciaRiesgoIncendio.jsx";
import teru from "../../../images/teru-incendio.png";
import { COLORES as C, type Respuesta } from "./datos.ts";

// Tamaños relativos al lienzo (cqmin), con mínimo y máximo legibles.
const letra = (min: number, cq: number, max: number) => ({ fontSize: `clamp(${min}px, ${cq}cqmin, ${max}px)` });

/** Teru dentro de un círculo. */
export function Teru({ fondo = C.amarillo, borde = C.granate }: { fondo?: string; borde?: string }) {
  return (
    <div
      className="relative aspect-square w-[24cqmin] overflow-hidden rounded-full border-[1.2cqmin]"
      style={{ background: fondo, borderColor: borde }}
    >
      {/* El dibujo está cortado a la izquierda y abajo: se agranda para esconder los cortes. */}
      <img src={teru} alt="Teru, el ave mascota" className="absolute left-[-10%] top-[4%] w-[115%] max-w-none" />
    </div>
  );
}

export function Escena1({ barrio, nota }: { barrio: string; nota: string }) {
  return (
    <div className="flex h-full items-center justify-center gap-[5cqw] px-[10cqw] pt-[8cqh] portrait:flex-col">
      <div className="w-1/2 rounded-3xl p-[4cqmin] shadow-[0_1.5cqmin_0_rgba(0,0,0,0.18)] portrait:w-full" style={{ background: C.amarillo }}>
        <p className="tracking-widest" style={letra(12, 3.2, 24)}>Datos del barrio</p>
        <h2 className="leading-tight" style={letra(26, 11, 82)}>{barrio}</h2>
        <p className="font-texto normal-case" style={letra(13, 3.4, 25)}>{nota}</p>
      </div>
      <div className="[&>svg]:h-[68cqh] portrait:[&>svg]:h-[36cqh]"><Edificio /></div>
    </div>
  );
}

/** Panel mostaza que barre desde abajo; permanece hasta el final. */
export function Escena2() {
  return (
    <motion.div
      className="absolute inset-x-[4cqw] bottom-[5cqh] top-[13cqh] rounded-[5cqmin]"
      style={{ background: C.mostaza }}
      initial={{ y: "110%" }}
      animate={{ y: 0 }}
      transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1] }}
    />
  );
}

/** Bordes rojos que parpadean (menos de 3 veces por segundo). */
export function Escena3() {
  return <div className="inu-borde-alerta pointer-events-none absolute inset-0 z-20" aria-hidden="true" />;
}

export function BarraAlerta() {
  return (
    <div className="inu-franja absolute inset-x-0 top-[13cqh] z-20 overflow-hidden py-[1cqmin]" role="alert" aria-label="Emergencia: inundación">
      <div className="inu-marquesina flex w-max whitespace-nowrap" aria-hidden="true">
        {Array.from({ length: 8 }, (_, i) => (
          <span key={i} className="mx-[1cqmin] rounded px-[1.5cqmin]" style={{ ...letra(13, 3.6, 28), background: C.granate, color: C.amarillo }}>
            ⚠ Emergencia – Inundación
          </span>
        ))}
      </div>
    </div>
  );
}

// El texto aparece letra por letra (0,04 s entre letras) sin cortar palabras.
function LetraPorLetra({ texto }: { texto: string }) {
  let n = 0;
  return (
    <h2 aria-label={texto} className="leading-tight" style={{ ...letra(20, 6.4, 48), color: C.amarillo }}>
      {texto.split(" ").map((palabra, p) => (
        <span key={p} aria-hidden="true">
          <span className="inline-block whitespace-nowrap">
            {[...palabra].map((caracter) => {
              const i = n++;
              return (
                <motion.span key={i} className="inline-block" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
                  {caracter}
                </motion.span>
              );
            })}
          </span>{" "}
        </span>
      ))}
    </h2>
  );
}

const OPCIONES: { id: Respuesta; texto: string; aria: string }[] = [
  { id: "si", texto: "Sí", aria: "Sí, estoy con niños" },
  { id: "no", texto: "No", aria: "No estoy con niños" },
  { id: "nino", texto: "Soy un niño", aria: "Soy un niño" },
];

export function ConsultaCiudadana({ barrio, onResponder }: { barrio: string; onResponder: (r: Respuesta) => void }) {
  return (
    <motion.fieldset
      className="rounded-3xl border-0 px-[4cqmin] py-[2cqmin] text-center"
      style={{ background: C.amarillo }}
      initial={{ opacity: 0, y: 30 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 1.8 }}
    >
      <legend className="sr-only">Consulta ciudadana en {barrio}</legend>
      <p className="font-texto font-bold normal-case" style={letra(15, 4, 30)}>¿Estás con niños?</p>
      <p className="font-texto normal-case" style={letra(11, 2.4, 17)}>Tu respuesta nos ayuda a orientarte en {barrio}.</p>
      <div className="mt-[1.5cqmin] flex flex-wrap justify-center gap-[2cqmin]">
        {OPCIONES.map((o) => (
          <button
            key={o.id}
            type="button"
            aria-label={o.aria}
            onClick={() => onResponder(o.id)}
            className="cursor-pointer rounded-full border-2 px-[4cqmin] py-[1cqmin] uppercase tracking-wider focus-visible:outline-4 focus-visible:outline-offset-2"
            style={{
              ...letra(14, 3.6, 26),
              borderColor: C.granate,
              background: o.id === "nino" ? "#FFD6DC" : C.granate,
              color: o.id === "nino" ? C.granate : "#fff",
            }}
          >
            {o.texto}
          </button>
        ))}
      </div>
    </motion.fieldset>
  );
}

export function Escena4({ barrio, onResponder }: { barrio: string; onResponder: (r: Respuesta) => void }) {
  return (
    <>
      <BarraAlerta />
      <div className="absolute inset-x-[7cqw] bottom-[7cqh] z-10 flex flex-col items-center gap-[2cqmin] text-center">
        <div className="rounded-2xl px-[3cqmin] py-[1cqmin]" style={{ background: C.granate }}>
          <LetraPorLetra texto={`Zona de riesgo de inundación – ${barrio}`} />
        </div>
        <ConsultaCiudadana barrio={barrio} onResponder={onResponder} />
      </div>
    </>
  );
}

export function ImagenTeruInundacion() {
  const [fallo, setFallo] = useState(false);
  return (
    <motion.div
      className="w-[min(520px,56cqh,80cqw)]"
      initial={{ scale: 0.85, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ duration: 0.7 }}
    >
      {fallo ? (
        <div className="flex aspect-square items-center justify-center rounded-3xl border-4 border-dashed font-texto normal-case" style={{ background: C.amarillo, borderColor: C.granate }}>
          teru-inundacion.png
        </div>
      ) : (
        <img
          src="/assets/images/teru-inundacion.png"
          alt="Teru mirando de frente, preocupado por la inundación"
          onError={() => setFallo(true)}
          className="aspect-square w-full rounded-3xl object-contain shadow-2xl"
          style={{ background: C.granate }}
        />
      )}
    </motion.div>
  );
}

const MENSAJES: Record<Respuesta, (barrio: string) => string> = {
  si: () => "Protege primero a los niños y ubícate en un lugar alto.",
  no: (barrio) => `Aléjate de arroyos y zonas bajas de ${barrio}.`,
  nino: () => "Busca a un adulto de confianza y quédate con él.",
};

export function Escena5({ barrio, respuesta }: { barrio: string; respuesta: Respuesta | null }) {
  return (
    <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-[2cqmin] px-[7cqw] pt-[11cqh]">
      {respuesta && (
        <p
          role="status"
          className="max-w-[90%] rounded-2xl px-[3cqmin] py-[1.5cqmin] text-center font-texto font-bold normal-case"
          style={{ ...(respuesta === "nino" ? letra(20, 5.4, 40) : letra(15, 3.8, 28)), background: C.amarillo }}
        >
          {MENSAJES[respuesta](barrio)}
        </p>
      )}
      <ImagenTeruInundacion />
    </div>
  );
}

/** Espacio reservado para el plan: se rellena con `children`. */
export function CuadradoPlan({ barrio, nota, children }: { barrio: string; nota?: string; children?: ReactNode }) {
  return (
    <motion.section
      aria-label="Plan de prevención"
      className="flex aspect-square w-[min(420px,64cqh,82cqw)] flex-col items-center justify-center overflow-auto rounded-3xl border-4 border-dashed p-[4cqmin] text-center"
      // El anillo amarillo separa el punteado dorado del panel mostaza.
      style={{ background: C.amarillo, borderColor: C.mostaza, boxShadow: `0 0 0 8px ${C.amarillo}, 0 18px 32px rgba(0, 0, 0, 0.22)` }}
      initial={{ scale: 0.8, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ duration: 0.8, delay: 0.4 }}
    >
      {children ?? (
        <>
          <h2 className="leading-tight" style={letra(22, 6.6, 46)}>Espacio de plan de prevención</h2>
          <p className="mt-[2cqmin] font-texto normal-case" style={letra(12, 2.8, 18)}>{nota ?? `Plan de gestión del riesgo – ${barrio}`}</p>
        </>
      )}
    </motion.section>
  );
}

export function Escena6({ barrio, nota, children }: { barrio: string; nota?: string; children?: ReactNode }) {
  return (
    <div className="absolute inset-0 z-10 flex items-center justify-center pt-[8cqh]">
      <CuadradoPlan barrio={barrio} nota={nota}>{children}</CuadradoPlan>
    </div>
  );
}
