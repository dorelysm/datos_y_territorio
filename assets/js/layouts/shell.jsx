// Estructura fija de la página: fondo, baldosas, edificios y zona de contenido.
import { Tiles } from "../components/tiles.jsx";

export function Shell({ children }) {
  return (
    <>
      <div className="fondo" aria-hidden="true">
        <Tiles />
      </div>
      <img className="edificio" src="/assets/images/edificio.png" alt="" />
      <img className="garcia" src="/assets/images/edificio-garcia.png" alt="" />
      <a className="logo" href="/">
        <img src="/assets/images/logo.png" alt="Datos y Territorios" />
      </a>
      <main className="contenido">{children}</main>
    </>
  );
}
