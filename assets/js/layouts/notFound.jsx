// Pantalla de error 404: la dirección escrita no existe.
import { SplitText } from "../components/splitText.jsx";

export function NotFoundLayout() {
  return (
    <div className="caja caja-404">
      <div className="tarjeta" role="alert">
        <img className="tarjeta-logo" src="/assets/images/logo.png" alt="Datos y Territorios" />
        <SplitText className="titulo-404" text="ERROR 404" />
        <p className="detalle">Algo anda mal: la página que buscas no existe.</p>
        <a className="boton" href="/">Volver al inicio</a>
      </div>
    </div>
  );
}
