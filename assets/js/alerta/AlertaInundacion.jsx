// Alerta de inundación (alerta.html).
import { SecuenciaRiesgo } from "./SecuenciaRiesgo.jsx";
import edificio from "../../images/cuervo-inundacion.png";

const IMAGEN = { src: edificio, alt: "Edificio en zona de riesgo de inundación", clase: "w-[92%]" };

export function AlertaInundacion({ onVerPlan }) {
  return (
    <main>
      <SecuenciaRiesgo
        riesgo="inundación"
        imagen={IMAGEN}
        nota="Esto tiene que estar focalizado con los arroyos que están cerca"
        onVerPlan={onVerPlan}
      />
    </main>
  );
}
