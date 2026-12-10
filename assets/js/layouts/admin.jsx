// Panel de analista y administrador: barra superior fina con las vistas y, debajo, la vista activa.
// En la vista Mapa, la barra lateral (capas, filtros, zonas) y el mapa a pantalla completa.
// Analista y administrador tienen también Prioridad (lista de inmuebles por riesgo) y Plan (indicadores);
// la ficha de un inmueble se abre como panel a la derecha desde la lista o desde el mapa.
// El administrador además tiene las vistas Usuarios y Alertas.
import { useCallback, useEffect, useRef, useState } from "react";
import { SimularAlerta } from "../components/simularAlerta.jsx";
import { MapaRiesgo } from "../components/mapaRiesgo.jsx";
import { ListaPriorizada } from "../components/listaPriorizada.jsx";
import { VistaPlan } from "../components/vistaPlan.jsx";
import { VistaZonas } from "../components/vistaZonas.jsx";
import { VistaAtlas } from "../components/vistaAtlas.jsx";
import { FichaInmueble } from "../components/fichaInmueble.jsx";
import { GestionUsuarios } from "../components/gestionUsuarios.jsx";
import { PuertaAviso } from "../components/avisoPrivacidad.jsx";
import { useMovil } from "../components/panelLateral.jsx";

const ROLES = { administrador: "administrador", analista: "analista" };

export function AdminLayout({ user, onLogout, onUserChange }) {
  const esAdmin = user.rol === "administrador";
  const vistas = esAdmin
    ? [{ id: "mapa", nombre: "Mapa" }, { id: "prioridad", nombre: "Prioridad" }, { id: "zonas", nombre: "Zonas" }, { id: "plan", nombre: "Plan" }, { id: "atlas", nombre: "Atlas" },
      { id: "usuarios", nombre: "Usuarios" }, { id: "alertas", nombre: "Alertas" }]
    : [{ id: "mapa", nombre: "Mapa" }, { id: "prioridad", nombre: "Prioridad" }, { id: "zonas", nombre: "Zonas" }, { id: "plan", nombre: "Plan" }, { id: "atlas", nombre: "Atlas" }];
  const [vista, setVista] = useState("mapa");
  const [zonaInicial, setZonaInicial] = useState("");
  const [chatAtlas, setChatAtlas] = useState([]); // conversación con Atlas: sobrevive al cambio de vista
  const [ficha, setFicha] = useState(null); // id del inmueble cuya ficha está abierta
  const disparador = useRef(null); // elemento que abrió la ficha, para devolverle el foco al cerrarla
  const actual = vistas.some((v) => v.id === vista) ? vista : "mapa";
  const enMapa = actual === "mapa";

  // Cajón de capas y filtros en pantallas angostas; al cerrarlo el foco vuelve al botón que lo abrió.
  const [cajon, setCajon] = useState(false);
  const boton = useRef(null);
  const estabaAbierto = useRef(false);
  const movil = useMovil();
  const cambiarCajon = useCallback((abierto) => setCajon(abierto), []);

  useEffect(() => {
    // Solo se devuelve el foco si el cajón se cerró en pantalla angosta (no al agrandar la ventana).
    if (estabaAbierto.current && !cajon && movil) boton.current?.focus();
    estabaAbierto.current = cajon;
  }, [cajon, movil]);

  const verInmueblesDeZona = useCallback((idZona) => {
    setZonaInicial(idZona);
    setFicha(null);
    setVista("prioridad");
  }, []);

  const abrirFicha = useCallback((id, elemento) => {
    disparador.current = elemento ?? document.activeElement;
    setFicha(id);
  }, []);
  const cerrarFicha = useCallback(() => {
    setFicha(null);
    const el = disparador.current;
    disparador.current = null;
    if (el?.isConnected) el.focus();
  }, []);

  // Al salir de la vista Mapa, el cajón se cierra.
  useEffect(() => {
    if (!enMapa) setCajon(false);
  }, [enMapa]);

  return (
    <div className="tablero">
      <header className="barra">
        <h1 className="barra-marca">
          <img src="/assets/images/logo.png" alt="Datos y Territorios" />
        </h1>
        <nav className={`barra-vistas${vistas.length === 1 ? " barra-vistas-unica" : ""}`} aria-label="Vistas del panel">
          <ul>
            {vistas.map((v) => (
              <li key={v.id}>
                {v.id === actual ? (
                  <span aria-current="page">{v.nombre}</span>
                ) : (
                  <button type="button" className="barra-vista" onClick={() => { setFicha(null); setVista(v.id); }}>{v.nombre}</button>
                )}
              </li>
            ))}
          </ul>
        </nav>
        {/* Sin el aviso aceptado no hay panel que abrir. */}
        {enMapa && user.aviso_aceptado_en && (
          <button ref={boton} type="button" className="barra-cajon" aria-expanded={cajon} aria-controls="panel-lateral"
            onClick={() => cambiarCajon(!cajon)}>
            Capas y filtros
          </button>
        )}
        <details className="perfil">
          <summary aria-label={`Perfil del ${ROLES[user.rol] ?? "usuario"}`}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="8" r="4.5" />
              <path d="M3 22c0-5 4-8 9-8s9 3 9 8z" />
            </svg>
          </summary>
          <div className="perfil-menu">
            <p>{user.username}</p>
            <button type="button" className="boton" onClick={onLogout}>Cerrar sesión</button>
          </div>
        </details>
      </header>

      {enMapa ? (
        <section id="mapa" className="panel-cuerpo" aria-label="Mapa interactivo">
          <PuertaAviso user={user} onAceptado={onUserChange}>
            <MapaRiesgo panelMovil={cajon} onPanelMovil={cambiarCajon} onFicha={abrirFicha} />
          </PuertaAviso>
        </section>
      ) : (
        <section className="panel-vista" aria-label={vistas.find((v) => v.id === actual)?.nombre}>
          <PuertaAviso user={user} onAceptado={onUserChange}>
            {actual === "prioridad" && <ListaPriorizada onFicha={abrirFicha} zonaInicial={zonaInicial} />}
            {actual === "zonas" && <VistaZonas onVerInmuebles={verInmueblesDeZona} />}
            {actual === "plan" && <VistaPlan />}
            {actual === "atlas" && <VistaAtlas historial={chatAtlas} setHistorial={setChatAtlas} />}
            {actual === "usuarios" && <GestionUsuarios />}
            {actual === "alertas" && <SimularAlerta />}
          </PuertaAviso>
        </section>
      )}
      {ficha && user.aviso_aceptado_en && <FichaInmueble id={ficha} onCerrar={cerrarFicha} />}
    </div>
  );
}
