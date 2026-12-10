// Entrada de sedimentacion.html. Espera la tipografía para que el título no salte.
import { createRoot } from "react-dom/client";
import "../pagina.css";
import { SecuenciaSedimentacion } from "./SecuenciaSedimentacion.jsx";

document.fonts.load('64px "Artisual Deco"').finally(() => {
  createRoot(document.getElementById("alerta")).render(<SecuenciaSedimentacion />);
});
