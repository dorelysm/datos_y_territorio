// Mapa interactivo de zonas de amenaza, cauces, inmuebles y eventos históricos (Leaflet + OpenStreetMap).
// Leaflet se usa directamente dentro de un efecto. Los popups se construyen con nodos DOM y
// textContent (nunca con cadenas HTML) para que ningún dato de la API pueda inyectar marcado.
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { obtenerCauces, obtenerEventos, obtenerInmuebles, obtenerZonas } from "../services/api.js";
import {
  clasesConcentracion, colorConcentracion, contarPorZona, familiaDe, filtrarEventos, gruposDeTipos, rangoDeAnios,
} from "./capaEventos.js";
import { FiltrosEventos } from "./filtrosEventos.jsx";

const COLOR_NIVEL = { alta: "#8e1b10", media: "#e8751a", baja: "#f2d94e" };
const COLOR_NIVEL_OTRO = "#6f8fb8";
const COLOR_TIPO = { inundacion: "#0b5c8e", deslizamiento: "#5b3a1a", incendio_forestal: "#a3150f" };
const DASH_TIPO = { inundacion: null, deslizamiento: "8 5", incendio_forestal: "2 5" };
const COLOR_ESTADO = { Bueno: "#12806f", Regular: "#f2c14e", Malo: "#3b0a5e" };
const COLOR_ESTADO_OTRO = "#555555";
const COLOR_FAMILIA = { ...COLOR_TIPO, otro: "#333333" };

const NOMBRE_TIPO = { inundacion: "Inundación", deslizamiento: "Deslizamiento", incendio_forestal: "Incendio forestal" };
const nombreTipo = (tipo) => NOMBRE_TIPO[tipo] ?? tipo ?? "Sin dato";
const nombreNivel = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");
const texto = (valor) => (valor === null || valor === undefined || valor === "" ? "Sin dato" : String(valor));

const colorNivel = (nivel) => COLOR_NIVEL[nivel] ?? COLOR_NIVEL_OTRO;
const colorEstado = (estado) => COLOR_ESTADO[estado] ?? COLOR_ESTADO_OTRO;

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

// Una fila por zona y nivel (así vienen las capas), con el número de inmuebles que cae en cada una.
function resumenZonas(zonas, inmuebles, eventosPorZona) {
  const conteo = new Map();
  for (const f of inmuebles?.features ?? []) {
    const clave = `${f.properties.id_zona}|${f.properties.nivel_amenaza ?? ""}|${f.properties.tipo_amenaza ?? ""}`;
    conteo.set(clave, (conteo.get(clave) ?? 0) + 1);
  }
  const vistas = new Set();
  return (zonas?.features ?? []).map(({ properties: p }) => {
    const primera = !vistas.has(p.id_zona);
    vistas.add(p.id_zona);
    return {
    ...p,
    inmuebles: inmuebles ? (conteo.get(`${p.id_zona}|${p.nivel_amenaza ?? ""}|${p.tipo_amenaza ?? ""}`) ?? 0) : null,
    // Los eventos se cuentan por zona (no por nivel): se muestran en la primera fila de cada zona.
    eventos: eventosPorZona ? (primera ? (eventosPorZona.get(p.id_zona) ?? 0) : "—") : null,
    };
  });
}

// Una sola figura por zona (la de mayor extensión), para que las capas superpuestas no sumen color.
// Se calcula una vez al montar el mapa, no en cada cambio del filtro.
function zonaMayor(features) {
  const mayores = new Map();
  for (const f of features) {
    const b = L.geoJSON(f).getBounds();
    const tam = (b.getNorth() - b.getSouth()) * (b.getEast() - b.getWest());
    if (!mayores.has(f.properties.id_zona) || tam > mayores.get(f.properties.id_zona).tam) mayores.set(f.properties.id_zona, { f, tam });
  }
  return [...mayores.values()].map(({ f }) => f);
}

export function MapaRiesgo() {
  const contenedor = useRef(null);
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [aviso, setAviso] = useState("");
  const [datos, setDatos] = useState({ zonas: null, inmuebles: null, eventos: null });
  const [filtro, setFiltro] = useState(null); // { tipos, desde, hasta }; null hasta tener eventos
  const capas = useRef(null); // grupos de Leaflet que se redibujan al cambiar el filtro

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

    // El marco cambia de alto (tabla abierta, giro del móvil): el mapa recalcula su tamaño.
    const observador = new ResizeObserver(() => mapa.invalidateSize());
    observador.observe(contenedor.current);

    let cancelado = false;
    const aborto = new AbortController();
    Promise.allSettled([
      obtenerZonas(aborto.signal), obtenerCauces(aborto.signal), obtenerInmuebles(aborto.signal), obtenerEventos(aborto.signal),
    ]).then(([z, c, i, ev]) => {
      if (cancelado) return;
      if (z.status !== "fulfilled") {
        setEstado("error");
        return;
      }
      const control = {};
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
          ]), { autoPan: !quieto() });
        },
      }).addTo(mapa);
      control["Zonas de amenaza"] = zonas;

      const faltan = [];
      if (c.status === "fulfilled") {
        control["Cauces"] = L.geoJSON(c.value, {
          style: { color: "#0b5c8e", weight: 3, opacity: 0.9 },
          onEachFeature: (f, capa) => capa.bindPopup(() => popup("Cauce", [
            ["Zona", f.properties.nombre_zona ?? f.properties.id_zona], ["Amenaza", nombreTipo(f.properties.tipo_amenaza)],
          ]), { autoPan: !quieto() }),
        }).addTo(mapa);
      } else faltan.push("cauces");

      if (i.status === "fulfilled") {
        control["Inmuebles"] = L.geoJSON(i.value, {
          pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: 5, weight: 1.5, color: "#ffffff", fillColor: colorEstado(f.properties.estado_estructural), fillOpacity: 0.95,
          }),
          onEachFeature: (f, capa) => {
            const p = f.properties;
            capa.bindPopup(() => popup(texto(p.direccion_aprox), [
              ["Inmueble", p.id_inmueble], ["Barrio", p.barrio], ["Zona", p.id_zona], ["Amenaza", nombreTipo(p.tipo_amenaza)],
              ["Nivel", nombreNivel(p.nivel_amenaza)], ["Uso", p.uso], ["Estado estructural", p.estado_estructural],
            ]), { autoPan: !quieto() });
          },
        }).addTo(mapa);
      } else faltan.push("inmuebles");

      if (ev.status === "fulfilled") {
        // Las dos capas de eventos empiezan apagadas; se llenan según el filtro. La concentración va en un
        // panel propio bajo las zonas para no tapar los popups ni los inmuebles.
        mapa.createPane("concentracion").style.zIndex = 380;
        capas.current = {
          eventos: L.layerGroup(),
          concentracion: L.layerGroup(),
          renderizador: L.canvas({ pane: "concentracion" }),
          mayores: zonaMayor(z.value.features),
          quieto,
        };
        control["Eventos históricos"] = capas.current.eventos;
        control["Concentración de eventos por zona"] = capas.current.concentracion;
      } else faltan.push("eventos");

      L.control.layers(null, control, { collapsed: true }).addTo(mapa);
      const limites = zonas.getBounds();
      if (limites.isValid()) mapa.fitBounds(limites, { padding: [20, 20], animate: !quieto() });
      const eventos = ev.status === "fulfilled" ? ev.value.features : null;
      setDatos({ zonas: z.value, inmuebles: i.status === "fulfilled" ? i.value : null, eventos });
      const rango = eventos && rangoDeAnios(eventos);
      if (eventos) {
        setFiltro({
          tipos: new Set(eventos.map((e) => e.properties.tipo_evento ?? "Sin dato")),
          desde: rango ? rango[0] : 0, hasta: rango ? rango[1] : 9999,
        });
      }
      setAviso(faltan.length ? `No se pudieron cargar estas capas: ${faltan.join(", ")}.` : "");
      setEstado("listo");
    });

    return () => {
      cancelado = true;
      aborto.abort();
      observador.disconnect();
      preferencia.removeEventListener("change", alCambiar);
      capas.current = null;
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

  // Redibuja las dos capas de eventos cuando cambia el filtro.
  useEffect(() => {
    const c = capas.current;
    if (!c || !porZona) return;
    const { quieto } = c;
    c.eventos.clearLayers();
    for (const e of visibles) {
      const p = e.properties;
      const [lng, lat] = e.geometry.coordinates;
      const color = COLOR_FAMILIA[familiaDe(p.tipo_evento).id];
      // Círculo grande, hueco (relleno blanco) y borde grueso: se distingue de los inmuebles sin depender del color.
      L.circleMarker([lat, lng], { radius: 8, weight: 4, color, fillColor: "#ffffff", fillOpacity: 1 })
        .bindPopup(() => popup(texto(p.tipo_evento), [
          ["Fecha", p.fecha], ["Zona", p.id_zona], ["Barrio", p.barrio],
          ["Viviendas afectadas", p.viviendas_afectadas], ["Personas afectadas", p.personas_afectadas],
        ]), { autoPan: !quieto() })
        .addTo(c.eventos);
    }
    c.concentracion.clearLayers();
    for (const f of c.mayores) {
      const n = porZona.get(f.properties.id_zona) ?? 0;
      L.geoJSON(f, {
        renderer: c.renderizador, interactive: false,
        style: { color: "#54278f", weight: 1, fillColor: colorConcentracion(n, clases), fillOpacity: 0.75 },
      }).addTo(c.concentracion);
    }
  }, [visibles, porZona, clases, estado]);

  return (
    <div className="mapa-contenido">
      <div className="mapa-marco">
        <div ref={contenedor} className="mapa-lienzo" role="region" aria-label="Mapa de zonas de amenaza, inmuebles y eventos históricos" />
        {estado === "cargando" && <p className="mapa-estado" role="status">Cargando el mapa…</p>}
        {estado === "error" && (
          <p className="mapa-estado mapa-estado-error" role="alert">
            No se pudo cargar el mapa. Revisa tu conexión y vuelve a ingresar a la página.
          </p>
        )}
      </div>
      {aviso && <p className="mapa-aviso" role="alert">{aviso}</p>}

      {filtro && (
        <FiltrosEventos grupos={grupos} anios={anios} filtro={filtro} visibles={visibles.length}
          total={datos.eventos.length} onChange={setFiltro} />
      )}

      <div className="mapa-leyenda" role="group" aria-label="Leyenda del mapa">
        <ul>
          <li className="mapa-leyenda-titulo">Nivel de amenaza (relleno)</li>
          <li><span className="muestra" style={{ background: COLOR_NIVEL.alta }} aria-hidden="true" />Alta</li>
          <li><span className="muestra" style={{ background: COLOR_NIVEL.media }} aria-hidden="true" />Media</li>
          <li><span className="muestra" style={{ background: COLOR_NIVEL.baja }} aria-hidden="true" />Baja</li>
          <li><span className="muestra" style={{ background: COLOR_NIVEL_OTRO }} aria-hidden="true" />Sin dato</li>
        </ul>
        <ul>
          <li className="mapa-leyenda-titulo">Tipo de amenaza (borde)</li>
          <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.inundacion }} aria-hidden="true" />Inundación (continuo)</li>
          <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.deslizamiento, borderTopStyle: "dashed" }} aria-hidden="true" />Deslizamiento (rayas)</li>
          <li><span className="muestra linea" style={{ borderTopColor: COLOR_TIPO.incendio_forestal, borderTopStyle: "dotted" }} aria-hidden="true" />Incendio forestal (puntos)</li>
        </ul>
        <ul>
          <li className="mapa-leyenda-titulo">Inmuebles (estado estructural)</li>
          {["Bueno", "Regular", "Malo"].map((e) => (
            <li key={e}><span className="muestra punto" style={{ background: COLOR_ESTADO[e] }} aria-hidden="true" />{e}</li>
          ))}
          <li><span className="muestra punto" style={{ background: COLOR_ESTADO_OTRO }} aria-hidden="true" />Sin dato</li>
        </ul>
        {datos.eventos && (
          <>
            <ul>
              <li className="mapa-leyenda-titulo">Eventos históricos (círculo hueco con borde grueso)</li>
              {["inundacion", "deslizamiento", "incendio_forestal"].map((id) => (
                <li key={id}>
                  <span className="muestra evento" style={{ borderColor: COLOR_FAMILIA[id] }} aria-hidden="true" />
                  {nombreTipo(id)}
                </li>
              ))}
            </ul>
            <ul>
              <li className="mapa-leyenda-titulo">Concentración de eventos por zona (eventos visibles)</li>
              {clases.map((c) => (
                <li key={c.etiqueta}><span className="muestra" style={{ background: c.color }} aria-hidden="true" />{c.etiqueta}</li>
              ))}
            </ul>
          </>
        )}
      </div>

      <details className="mapa-tabla">
        <summary>Ver las zonas de amenaza como tabla</summary>
        {estado === "listo" && (
          <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de zonas de amenaza">
            <table>
              <caption>
                Zonas de amenaza, inmuebles en cada una y eventos históricos por zona
                {porZona && " (los eventos se cuentan una vez por zona, en su primera fila)"}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Zona</th>
                  <th scope="col">Nombre</th>
                  <th scope="col">Tipo de amenaza</th>
                  <th scope="col">Nivel</th>
                  <th scope="col">Inmuebles</th>
                  {porZona && <th scope="col">Eventos (filtro actual)</th>}
                </tr>
              </thead>
              <tbody>
                {filas.map((f, n) => (
                  <tr key={n}>
                    <th scope="row">{texto(f.id_zona)}</th>
                    <td>{texto(f.nombre_zona)}</td>
                    <td>{nombreTipo(f.tipo_amenaza)}</td>
                    <td>{nombreNivel(f.nivel_amenaza)}</td>
                    <td>{f.inmuebles === null ? "Sin dato" : f.inmuebles}</td>
                    {porZona && <td>{f.eventos}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </details>

      {datos.eventos && (
        <details className="mapa-tabla">
          <summary>Ver los eventos visibles como tabla</summary>
          <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de eventos visibles">
            <table>
              <caption>Eventos históricos que cumplen el filtro actual, del más reciente al más antiguo</caption>
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Tipo</th>
                  <th scope="col">Zona</th>
                  <th scope="col">Barrio</th>
                  <th scope="col">Viviendas afectadas</th>
                  <th scope="col">Personas afectadas</th>
                </tr>
              </thead>
              <tbody>
                {eventosOrdenados.map((e) => (
                  <tr key={e.properties.id_evento}>
                    <th scope="row">{texto(e.properties.fecha)}</th>
                    <td>{texto(e.properties.tipo_evento)}</td>
                    <td>{texto(e.properties.id_zona)}</td>
                    <td>{texto(e.properties.barrio)}</td>
                    <td>{texto(e.properties.viviendas_afectadas)}</td>
                    <td>{texto(e.properties.personas_afectadas)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}
