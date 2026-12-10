// Simulación de riesgo de incendios. No es una página: se abre encima de la
// pantalla actual cuando el usuario busca un barrio y pulsa "Simulación".
//
//   <FireRiskSimulation isSimulationActive={activa} barrio={barrio} onClose={() => setActiva(false)} />
import { VentanaSimulacion } from "./VentanaSimulacion.jsx";
import { SecuenciaRiesgoIncendio } from "./SecuenciaRiesgoIncendio.jsx";

export function FireRiskSimulation({ isSimulationActive, barrio, recomendaciones, onClose, onVerPlan }) {
  // Se desmonta al cerrar: la próxima simulación empieza desde cero.
  if (!isSimulationActive) return null;
  return (
    <VentanaSimulacion etiqueta="Simulación de riesgo de incendios" onClose={onClose}>
      <SecuenciaRiesgoIncendio barrio={barrio} recomendaciones={recomendaciones} onClose={onClose} onVerPlan={onVerPlan} />
    </VentanaSimulacion>
  );
}
