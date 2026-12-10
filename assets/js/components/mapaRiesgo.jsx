// Mapa interactivo de zonas de amenaza, cauces, inmuebles y eventos históricos (Leaflet + OpenStreetMap).
// Leaflet se usa directamente dentro de un efecto. Los popups se construyen con nodos DOM y
// textContent (nunca con cadenas HTML) para que ningún dato de la API pueda inyectar marcado.
// El mapa ocupa todo el espacio del panel; capas, filtros y zonas viven en la barra lateral.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { obtenerCauces, obtenerEventos, obtenerInmuebles, obtenerRiesgoZonas, obtenerZonas } from "../services/api.js";
import {
  clasesConcentracion, colorConcentracion, contarPorZona, familiaDe, filtrarEventos, gruposDeTipos, rangoDeAnios,
} from "./capaEventos.js";
import { FiltrosEventos } from "./filtrosEventos.jsx";
import { LeyendaMapa } from "./leyendaMapa.jsx";
import { ListaZonas, listarZonas } from "./listaZonas.jsx";
import {
  CAPA_CAUCES, CAPA_CONCENTRACION, CAPA_EVENTOS, CAPA_INMUEBLES, CAPA_ZONAS,
  COLOR_FAMILIA, COLOR_TIPO, DASH_TIPO, colorEstado, colorNivel, nombreNivel, nombreTipo, texto,
} from "./mapaComun.js";
import { PanelLateral, SeccionPanel, useMovil, usePlegado } from "./panelLateral.jsx";
import { TablaEventos, TablaZonas, resumenZonas } from "./tablasMapa.jsx";

function popup(titulo, filas) {
  const caja = document.createElement("div");
  caja.className = "mapa-popup";
  const h = document.createElement("strong");
  h.textContent = titulo;
  caja.appendChild(h);
  for (const [etiqueta, valor] of filas) {
    const p = document.createElement("p");
    const e = document.createElement("span");
    e.textContent = `${etiqueta}: `;
    e.className = "mapa-popup-etiqueta";
    p.appendChild(e);
    p.appendChild(document.createTextNode(texto(valor)));
    caja.appendChild(p);
  }
  return caja;
}

// Popup de un inmueble: sus datos y, si el modelo ya corrió, su puntaje y lo que más lo sube.
// El diamante de riesgo es solo para zonas (barra lateral); el inmueble ya muestra su nivel de amenaza.
function botonFicha(caja, p, onFicha) {
  if (!onFicha) return caja;
  const ver = document.createElement("button");
  ver.type = "button";
  ver.className = "boton mapa-popup-ficha";
  ver.textContent = "Ver ficha";
  ver.setAttribute("aria-label", `Ver ficha del inmueble ${texto(p.id_inmueble)}`);
  ver.addEventListener("click", () => onFicha(p.id_inmueble, ver));
  caja.appendChild(ver);
  return caja;
}

function popupInmueble(p, filas, onFicha) {
  const caja = popup(texto(p.direccion_aprox), filas);
  if (p.dato_imputado) {
    const aviso = document.createElement("p");
    aviso.textContent = "Dato imputado: material/estado rellenado con el valor más frecuente de la zona";
    caja.appendChild(aviso);
  }
  if (p.puntaje === null || p.puntaje === undefined) return botonFicha(caja, p, onFicha);
  const bloque = document.createElement("div");
  bloque.className = "popup-riesgo";
  const lado = document.createElement("div");
  lado.className = "popup-riesgo-texto";
  const nivel = document.createElement("span");
  nivel.className = "popup-riesgo-nivel";
  nivel.textContent = `${texto(p.nivel_riesgo)} · ${p.puntaje}`;
  lado.appendChild(nivel);
  const titulo = document.createElement("div");
  titulo.className = "mapa-popup-etiqueta";
  titulo.textContent = "Lo que más pesa:";
  lado.appendChild(titulo);
  const lista = document.createElement("ul");
  for (const v of p.top_variables ?? []) {
    const li = document.createElement("li");
    li.textContent = v;
    lista.appendChild(li);
  }
  lado.appendChild(lista);
  bloque.appendChild(lado);
  caja.appendChild(bloque);
  return botonFicha(caja, p, onFicha);
}

// Una sola figura por zona (la de mayor extensión), para que las capas superpuestas no sumen color.
// Se calcula una vez al montar el mapa, no en cada cambio del filtro.
function zonaMayor(features) {
  const mayores = new Map();
  for (const f of features) {
    const b = L.geoJSON(f).getBounds();
    const tam = (b.getNorth() - b.getSouth()) * (b.getEast() - b.getWest());
    if (!mayores.has(f.properties.id_zona) || tam > mayores.get(f.properties.id_zona).tam) {
      mayores.set(f.properties.id_zona, { f, tam, limites: b });
    }
  }
  return new Map([...mayores].map(([id, { f, limites }]) => [id, { f, limites }]));
}

// La leyenda es un control de Leaflet abajo a la izquierda: los popups dejan ese margen al abrirse.
const opcionesPopup = (quieto) => ({
  autoPan: !quieto(), autoPanPaddingTopLeft: [10, 10], autoPanPaddingBottomRight: [10, 60],
});

// Leyenda abierta por defecto solo en pantallas amplias (no tapa el mapa en las pequeñas).
const leyendaAbiertaPorDefecto = () => window.innerWidth >= 1200 && window.innerHeight >= 900;

const CAPAS_INICIALES = {
  [CAPA_ZONAS]: true, [CAPA_CAUCES]: true, [CAPA_INMUEBLES]: true, [CAPA_EVENTOS]: false, [CAPA_CONCENTRACION]: false,
};

export function MapaRiesgo({ panelMovil, onPanelMovil, onFicha }) {
  const contenedor = useRef(null);
  const api = useRef(null); // mapa de Leaflet y sus capas, para los efectos que lo actualizan
  const resaltado = useRef(null);
  const fichaRef = useRef(onFicha); // el efecto del mapa corre una vez: el popup lee siempre la última función
  fichaRef.current = onFicha;
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [aviso, setAviso] = useState("");
  const [datos, setDatos] = useState({ zonas: null, inmuebles: null, eventos: null, riesgoZonas: null });
  const [filtro, setFiltro] = useState(null); // { tipos, desde, hasta }; null hasta tener eventos
  const [disponibles, setDisponibles] = useState([]); // capas que sí llegaron de la API
  const [activas, setActivas] = useState(CAPAS_INICIALES);
  const [leyendaAbierta, setLeyendaAbierta] = useState(leyendaAbiertaPorDefecto);
  const [contenedorLeyenda, setContenedorLeyenda] = useState(null);
  const [plegado, setPlegado] = usePlegado();
  const movil = useMovil();

  useEffect(() => {
    const preferencia = window.matchMedia("(prefers-reduced-motion: reduce)");
    const quieto = () => preferencia.matches;
    const movimiento = () => ({
      zoomAnimation: !quieto(), fadeAnimation: !quieto(), markerZoomAnimation: !quieto(), inertia: !quieto(),
    });
    const mapa = L.map(contenedor.current, { preferCanvas: true, ...movimiento() }).setView([4.6, -74.1], 11);
    // Si la preferencia cambia con la página abierta, las opciones se actualizan (los popups y el
    // encuadre la leen cada vez que se usan).
    const alCambiar = () => Object.assign(mapa.options, movimiento());
    preferencia.addEventListener("change", alCambiar);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      referrerPolicy: "strict-origin-when-cross-origin",
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">colaboradores de OpenStreetMap</a>',
    }).addTo(mapa);

    // El marco cambia de tamaño (panel plegado, giro del móvil): el mapa recalcula el suyo.
    const observador = new ResizeObserver(() => mapa.invalidateSize());
    observador.observe(contenedor.current);

    let cancelado = false;
    const aborto = new AbortController();
    Promise.allSettled([
      obtenerZonas(aborto.signal), obtenerCauces(aborto.signal), obtenerInmuebles(aborto.signal), obtenerEventos(aborto.signal),
      obtenerRiesgoZonas(aborto.signal),
    ]).then(([z, c, i, ev, rz]) => {
      if (cancelado) return;
      if (z.status !== "fulfilled") {
        setEstado("error");
        return;
      }
      const control = {}; // nombre de la capa -> capa de Leaflet; los interruptores del panel la agregan o quitan
      const zonas = L.geoJSON(z.value, {
        style: (f) => ({
          color: COLOR_TIPO[f.properties.tipo_amenaza] ?? "#333333",
          dashArray: DASH_TIPO[f.properties.tipo_amenaza] ?? null,
          weight: 2,
          fillColor: colorNivel(f.properties.nivel_amenaza),
          fillOpacity: 0.4,
        }),
        onEachFeature: (f, capa) => {
          const p = f.properties;
          capa.bindPopup(() => popup(texto(p.nombre_zona), [
            ["Zona", p.id_zona], ["Amenaza", nombreTipo(p.tipo_amenaza)], ["Nivel", nombreNivel(p.nivel_amenaza)],
            ["Localidad", p.localidad], ["Barrios", p.barrios], ["Umbral de lluvia (mm/h)", p.umbral_lluvia_mm_h],
          ]), opcionesPopup(quieto));
        },
      }).addTo(mapa);
      control["Zonas de amenaza"] = zonas;

      const faltan = [];
      if (c.status === "fulfilled") {
        control["Cauces"] = L.geoJSON(c.value, {
          style: { color: "#0b5c8e", weight: 3, opacity: 0.9 },
          onEachFeature: (f, capa) => capa.bindPopup(() => popup("Cauce", [
            ["Zona", f.properties.nombre_zona ?? f.properties.id_zona], ["Amenaza", nombreTipo(f.properties.tipo_amenaza)],
          ]), opcionesPopup(quieto)),
        }).addTo(mapa);
      } else faltan.push("cauces");

      if (i.status === "fulfilled") {
        control["Inmuebles"] = L.geoJSON(i.value, {
          pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: 5, weight: 1.5, color: "#ffffff", fillColor: colorEstado(f.properties.estado_estructural), fillOpacity: 0.95,
          }),
          onEachFeature: (f, capa) => {
            const p = f.properties;
            capa.bindPopup(() => popupInmueble(p, [
              ["Inmueble", p.id_inmueble], ["Barrio", p.barrio], ["Zona", p.id_zona], ["Amenaza", nombreTipo(p.tipo_amenaza)],
              ["Nivel", nombreNivel(p.nivel_amenaza)], ["Uso", p.uso], ["Estado estructural", p.estado_estructural],
            ], fichaRef.current ? (...a) => fichaRef.current?.(...a) : null), opcionesPopup(quieto));
          },
        }).addTo(mapa);
      } else faltan.push("inmuebles");

      // Las dos capas de eventos empiezan apagadas; se llenan según el filtro. La concentración va en un
      // panel propio bajo las zonas para no tapar los popups ni los inmuebles.
      const mayores = zonaMayor(z.value.features);
      api.current = { mapa, capas: control, mayores, quieto };
      if (ev.status === "fulfilled") {
        mapa.createPane("concentracion").style.zIndex = 380;
        Object.assign(api.current, {
          eventos: L.layerGroup(), concentracion: L.layerGroup(), renderizador: L.canvas({ pane: "concentracion" }),
        });
        control["Eventos históricos"] = api.current.eventos;
        control["Concentración de eventos por zona"] = api.current.concentracion;
      } else faltan.push("eventos");

      // Un popup al abrirse recoge la leyenda para no quedar debajo de ella.
      mapa.on("popupopen", () => setLeyendaAbierta(false));
      const leyenda = L.control({ position: "bottomleft" });
      leyenda.onAdd = () => {
        const caja = L.DomUtil.create("div", "leyenda-control");
        L.DomEvent.disableClickPropagation(caja);
        L.DomEvent.disableScrollPropagation(caja);
        return caja;
      };
      leyenda.addTo(mapa);
      setContenedorLeyenda(leyenda.getContainer());
      const limites = zonas.getBounds();
      mapa.invalidateSize({ animate: false }); // el marco pudo cambiar de tamaño mientras llegaban los datos
      if (limites.isValid()) mapa.fitBounds(limites, { padding: [20, 20], animate: !quieto() });
      const eventos = ev.status === "fulfilled" ? ev.value.features : null;
      const riesgoZonas = rz.status === "fulfilled" && rz.value.length
        ? new Map(rz.value.map((r) => [r.id_zona, r])) : null;
      setDatos({ zonas: z.value, inmuebles: i.status === "fulfilled" ? i.value : null, eventos, riesgoZonas });
      const rango = eventos && rangoDeAnios(eventos);
      if (eventos) {
        setFiltro({
          tipos: new Set(eventos.map((e) => e.properties.tipo_evento ?? "Sin dato")),
          desde: rango ? rango[0] : 0, hasta: rango ? rango[1] : 9999,
        });
      }
      setDisponibles(Object.keys(control));
      setAviso(faltan.length ? `No se pudieron cargar estas capas: ${faltan.join(", ")}.` : "");
      setEstado("listo");
    });

    return () => {
      cancelado = true;
      aborto.abort();
      clearTimeout(resaltado.current?.temporizador);
      observador.disconnect();
      preferencia.removeEventListener("change", alCambiar);
      api.current = null;
      mapa.remove();
    };
  }, []);

  const rango = useMemo(() => (datos.eventos ? rangoDeAnios(datos.eventos) : null), [datos.eventos]);
  const grupos = useMemo(() => (datos.eventos ? gruposDeTipos(datos.eventos) : []), [datos.eventos]);
  const anios = useMemo(() => (rango ? Array.from({ length: rango[1] - rango[0] + 1 }, (_, n) => rango[0] + n) : null), [rango]);
  const visibles = useMemo(() => (datos.eventos && filtro ? filtrarEventos(datos.eventos, filtro, rango) : []), [datos.eventos, filtro, rango]);
  const eventosOrdenados = useMemo(
    () => [...visibles].sort((a, b) => String(b.properties.fecha ?? "").localeCompare(String(a.properties.fecha ?? ""))),
    [visibles],
  );
  const porZona = useMemo(() => (datos.eventos ? contarPorZona(visibles) : null), [datos.eventos, visibles]);
  const clases = useMemo(() => clasesConcentracion(Math.max(0, ...(porZona?.values() ?? []))), [porZona]);
  const filas = useMemo(() => resumenZonas(datos.zonas, datos.inmuebles, porZona), [datos, porZona]);
  const zonasLista = useMemo(() => listarZonas(datos.zonas, porZona), [datos.zonas, porZona]);

  // Enciende o apaga cada capa según los interruptores del panel.
  useEffect(() => {
    const a = api.current;
    if (!a) return;
    for (const [nombre, capa] of Object.entries(a.capas)) {
      const quiere = Boolean(activas[nombre]);
      if (quiere && !a.mapa.hasLayer(capa)) a.mapa.addLayer(capa);
      if (!quiere && a.mapa.hasLayer(capa)) a.mapa.removeLayer(capa);
    }
  }, [activas, estado]);

  // Redibuja las dos capas de eventos cuando cambia el filtro.
  useEffect(() => {
    const a = api.current;
    if (!a?.eventos || !porZona) return;
    const { quieto } = a;
    a.eventos.clearLayers();
    for (const e of visibles) {
      const p = e.properties;
      const [lng, lat] = e.geometry.coordinates;
      const color = COLOR_FAMILIA[familiaDe(p.tipo_evento).id];
      // Círculo grande, hueco (relleno blanco) y borde grueso: se distingue de los inmuebles sin depender del color.
      L.circleMarker([lat, lng], { radius: 8, weight: 4, color, fillColor: "#ffffff", fillOpacity: 1 })
        .bindPopup(() => popup(texto(p.tipo_evento), [
          ["Fecha", p.fecha], ["Zona", p.id_zona], ["Barrio", p.barrio],
          ["Viviendas afectadas", p.viviendas_afectadas], ["Personas afectadas", p.personas_afectadas],
        ]), opcionesPopup(quieto))
        .addTo(a.eventos);
    }
    a.concentracion.clearLayers();
    for (const [id, { f }] of a.mayores) {
      const n = porZona.get(id) ?? 0;
      L.geoJSON(f, {
        renderer: a.renderizador, interactive: false,
        style: { color: "#54278f", weight: 1, fillColor: colorConcentracion(n, clases), fillOpacity: 0.75 },
      }).addTo(a.concentracion);
    }
  }, [visibles, porZona, clases, estado]);

  // Lleva el mapa a una zona y la resalta un instante (sin animación si se pidió reducir el movimiento).
  const irAZona = useCallback((id) => {
    const a = api.current;
    const zona = a?.mayores.get(id);
    if (!zona) return;
    // El margen inferior deja libre el alto actual de la leyenda.
    const alto = contenedorLeyenda?.offsetHeight ?? 0;
    const margen = { paddingTopLeft: [30, 30], paddingBottomRight: [30, 30 + alto] };
    if (a.quieto()) a.mapa.fitBounds(zona.limites, { ...margen, animate: false });
    else a.mapa.flyToBounds(zona.limites, { ...margen, duration: 0.8 });
    if (resaltado.current) {
      clearTimeout(resaltado.current.temporizador);
      resaltado.current.capa.remove();
    }
    const capa = L.geoJSON(zona.f, { interactive: false, style: { color: "#ffffff", weight: 5, fillOpacity: 0 } }).addTo(a.mapa);
    resaltado.current = { capa, temporizador: setTimeout(() => capa.remove(), 2000) };
    if (movil) onPanelMovil?.(false);
  }, [movil, onPanelMovil, contenedorLeyenda]);

  // Al salir de la pantalla angosta el cajón no debe quedar "abierto" para la próxima vez.
  useEffect(() => {
    if (!movil && panelMovil) onPanelMovil?.(false);
  }, [movil, panelMovil, onPanelMovil]);

  const alternarCapa = (nombre, valor) => setActivas((previas) => ({ ...previas, [nombre]: valor }));
  const cerrarCajon = useCallback(() => onPanelMovil?.(false), [onPanelMovil]);
  const activasReales = Object.fromEntries(disponibles.map((n) => [n, activas[n]]));
  const nInmuebles = datos.inmuebles?.features.length;
  const nZonas = new Set((datos.zonas?.features ?? []).map((f) => f.properties.id_zona)).size;

  return (
    <div className="panel-grid" data-plegado={!movil && plegado}>
      {panelMovil && movil && <div className="panel-velo" aria-hidden="true" onClick={cerrarCajon} />}
      <PanelLateral movil={movil} abierto={Boolean(panelMovil)} onCerrar={cerrarCajon} plegado={plegado} onPlegar={setPlegado}>
        {aviso && <p className="mapa-aviso" role="alert">{aviso}</p>}
        <SeccionPanel titulo="Resumen" abierta>
          <ul className="resumen-chips">
            <li><strong>{estado === "listo" ? nZonas : "…"}</strong> zonas</li>
            <li><strong>{nInmuebles ?? "—"}</strong> inmuebles</li>
            <li><strong>{datos.eventos ? visibles.length : "—"}</strong> eventos visibles</li>
          </ul>
        </SeccionPanel>

        <SeccionPanel titulo="Capas" abierta>
          <ul className="capas-lista">
            {disponibles.map((nombre) => (
              <li key={nombre}>
                <label className="interruptor">
                  <input type="checkbox" role="switch" checked={Boolean(activas[nombre])}
                    onChange={(e) => alternarCapa(nombre, e.target.checked)} />
                  <span className="interruptor-pista" aria-hidden="true" />
                  {nombre}
                </label>
              </li>
            ))}
          </ul>
        </SeccionPanel>

        {filtro && (
          <SeccionPanel titulo="Filtrar eventos">
            <FiltrosEventos grupos={grupos} anios={anios} filtro={filtro} visibles={visibles.length}
              total={datos.eventos.length} onChange={setFiltro} />
          </SeccionPanel>
        )}

        <SeccionPanel titulo="Zonas">
          {estado === "listo" && (
            <>
              <ListaZonas zonas={zonasLista} onElegir={irAZona} riesgo={datos.riesgoZonas} />
              <TablaZonas filas={filas} conEventos={Boolean(porZona)} />
              {datos.eventos && <TablaEventos eventos={eventosOrdenados} />}
            </>
          )}
        </SeccionPanel>
      </PanelLateral>

      <div className="mapa-marco" inert={panelMovil && movil ? true : undefined}>
        <div ref={contenedor} className="mapa-lienzo" role="region" aria-label="Mapa de zonas de amenaza, inmuebles y eventos históricos" />
        {estado === "listo" && contenedorLeyenda && createPortal(
          <LeyendaMapa activas={activasReales} clases={clases} abierta={leyendaAbierta}
            onAlternar={() => setLeyendaAbierta(!leyendaAbierta)} />,
          contenedorLeyenda,
        )}
        {estado === "cargando" && <p className="mapa-estado" role="status">Cargando el mapa…</p>}
        {estado === "error" && (
          <p className="mapa-estado mapa-estado-error" role="alert">
            No se pudo cargar el mapa. Revisa tu conexión y vuelve a ingresar a la página.
          </p>
        )}
      </div>
    </div>
  );
}
