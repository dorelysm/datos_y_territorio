// Simulación de inundación del barrio consultado, abierta encima de la pantalla actual.
import { VentanaSimulacion } from "./VentanaSimulacion.jsx";
import { PlanResumen } from "./PlanResumen.jsx";
import { SecuenciaInundacionBarrios } from "./inundacion/SecuenciaInundacionBarrios.tsx";

export function FloodSimulation({ barrio, nivel, recomendaciones, onClose, onVerPlan }) {
  return (
    <VentanaSimulacion etiqueta="Simulación de riesgo de inundación" onClose={onClose}>
      <SecuenciaInundacionBarrios barrio={barrio} nivel={nivel} onClose={onClose}>
        <PlanResumen recomendaciones={recomendaciones} onVerPlan={onVerPlan} />
      </SecuenciaInundacionBarrios>
    </VentanaSimulacion>
  );
}
