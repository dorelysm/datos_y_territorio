// Simulación de sedimentación, abierta encima de la pantalla actual.
import { VentanaSimulacion } from "./VentanaSimulacion.jsx";
import { SecuenciaSedimentacion } from "./sedimentacion/SecuenciaSedimentacion.jsx";

export function SedimentSimulation({ onClose }) {
  return (
    <VentanaSimulacion etiqueta="Simulación de riesgo de sedimentación" onClose={onClose}>
      <SecuenciaSedimentacion onClose={onClose} />
    </VentanaSimulacion>
  );
}
