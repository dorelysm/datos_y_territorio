// Entrada de la página de alerta (alerta.html). Es independiente de la SPA principal.
import { createRoot } from "react-dom/client";
import "./alerta.css";
import "./pagina.css";
import { AlertaInundacion } from "./AlertaInundacion.jsx";

const mostrar = () => createRoot(document.getElementById("alerta")).render(<AlertaInundacion />);

// StrokeText mide las letras al montarse: la fuente tiene que estar cargada antes.
document.fonts.load('128px "Artisual Deco"').then(mostrar, mostrar);
