// Entrada de alerta.html: la simulación de inundación como página suelta.
import { createRoot } from "react-dom/client";
import "./pagina.css";
import { SecuenciaInundacionBarrios } from "./inundacion/SecuenciaInundacionBarrios.tsx";

createRoot(document.getElementById("alerta")).render(<SecuenciaInundacionBarrios />);
