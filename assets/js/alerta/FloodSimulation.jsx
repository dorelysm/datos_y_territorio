// Simulación de inundación por barrio, abierta encima de la pantalla actual.
import { VentanaSimulacion } from "./VentanaSimulacion.jsx";
import { SecuenciaInundacionBarrios } from "./inundacion/SecuenciaInundacionBarrios.tsx";

export function FloodSimulation({ onClose }) {
  return (
    <VentanaSimulacion etiqueta="Simulación de riesgo de inundación" onClose={onClose}>
      <SecuenciaInundacionBarrios onClose={onClose} notaPlan="incendio-alert" />
    </VentanaSimulacion>
  );
}
