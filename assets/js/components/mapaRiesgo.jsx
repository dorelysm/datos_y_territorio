// Mapa interactivo de zonas de amenaza, cauces e inmuebles (Leaflet + OpenStreetMap).
// Leaflet se usa directamente dentro de un efecto. Los popups se construyen con nodos DOM y
// textContent (nunca con cadenas HTML) para que ningún dato de la API pueda inyectar marcado.
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { obtenerCauces, obtenerInmuebles, obtenerZonas } from "../services/api.js";

const COLOR_NIVEL = { alta: "#8e1b10", media: "#e8751a", baja: "#f2d94e" };
const COLOR_NIVEL_OTRO = "#6f8fb8";
const COLOR_TIPO = { inundacion: "#0b5c8e", deslizamiento: "#5b3a1a", incendio_forestal: "#a3150f" };
const DASH_TIPO = { inundacion: null, deslizamiento: "8 5", incendio_forestal: "2 5" };
const COLOR_ESTADO = { Bueno: "#12806f", Regular: "#f2c14e", Malo: "#3b0a5e" };
const COLOR_ESTADO_OTRO = "#555555";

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
function resumenZonas(zonas, inmuebles) {
  const conteo = new Map();
  for (const f of inmuebles?.features ?? []) {
    const clave = `${f.properties.id_zona}|${f.properties.nivel_amenaza ?? ""}|${f.properties.tipo_amenaza ?? ""}`;
    conteo.set(clave, (conteo.get(clave) ?? 0) + 1);
  }
  return (zonas?.features ?? []).map(({ properties: p }) => ({
    ...p,
    inmuebles: inmuebles ? (conteo.get(`${p.id_zona}|${p.nivel_amenaza ?? ""}|${p.tipo_amenaza ?? ""}`) ?? 0) : null,
  }));
}

export function MapaRiesgo() {
  const contenedor = useRef(null);
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [aviso, setAviso] = useState("");
  const [datos, setDatos] = useState({ zonas: null, inmuebles: null });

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
    Promise.allSettled([obtenerZonas(aborto.signal), obtenerCauces(aborto.signal), obtenerInmuebles(aborto.signal)]).then(([z, c, i]) => {
      if (cancelado) return;
      if (z.status !== "fulfilled") {
        setEstado("error");
        return;
      }
      const capas = {};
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
      capas["Zonas de amenaza"] = zonas;

      const faltan = [];
      if (c.status === "fulfilled") {
        capas["Cauces"] = L.geoJSON(c.value, {
          style: { color: "#0b5c8e", weight: 3, opacity: 0.9 },
          onEachFeature: (f, capa) => capa.bindPopup(() => popup("Cauce", [
            ["Zona", f.properties.nombre_zona ?? f.properties.id_zona], ["Amenaza", nombreTipo(f.properties.tipo_amenaza)],
          ]), { autoPan: !quieto() }),
        }).addTo(mapa);
      } else faltan.push("cauces");

      if (i.status === "fulfilled") {
        capas["Inmuebles"] = L.geoJSON(i.value, {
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

      L.control.layers(null, capas, { collapsed: true }).addTo(mapa);
      const limites = zonas.getBounds();
      if (limites.isValid()) mapa.fitBounds(limites, { padding: [20, 20], animate: !quieto() });
      setDatos({ zonas: z.value, inmuebles: i.status === "fulfilled" ? i.value : null });
      setAviso(faltan.length ? `No se pudieron cargar estas capas: ${faltan.join(", ")}.` : "");
      setEstado("listo");
    });

    return () => {
      cancelado = true;
      aborto.abort();
      observador.disconnect();
      preferencia.removeEventListener("change", alCambiar);
      mapa.remove();
    };
  }, []);

  const filas = useMemo(() => resumenZonas(datos.zonas, datos.inmuebles), [datos]);

  return (
    <div className="mapa-contenido">
      <div className="mapa-marco">
        <div ref={contenedor} className="mapa-lienzo" role="region" aria-label="Mapa de zonas de amenaza e inmuebles" />
        {estado === "cargando" && <p className="mapa-estado" role="status">Cargando el mapa…</p>}
        {estado === "error" && (
          <p className="mapa-estado mapa-estado-error" role="alert">
            No se pudo cargar el mapa. Revisa tu conexión y vuelve a ingresar a la página.
          </p>
        )}
      </div>
      {aviso && <p className="mapa-aviso" role="alert">{aviso}</p>}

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
      </div>

      <details className="mapa-tabla">
        <summary>Ver las zonas de amenaza como tabla</summary>
        {estado === "listo" && (
          <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de zonas de amenaza">
            <table>
              <caption>Zonas de amenaza y número de inmuebles en cada una</caption>
              <thead>
                <tr>
                  <th scope="col">Zona</th>
                  <th scope="col">Nombre</th>
                  <th scope="col">Tipo de amenaza</th>
                  <th scope="col">Nivel</th>
                  <th scope="col">Inmuebles</th>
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
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </details>
    </div>
  );
}
