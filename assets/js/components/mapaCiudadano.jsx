// Mapa público de zonas de amenaza y cauces (Leaflet + OpenStreetMap), sin inmuebles ni eventos.
// Los conteos vienen de /api/publico/zonas (ya con «menos de 5»). Los popups se construyen con nodos DOM
// y textContent (nunca con cadenas HTML).
import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { obtenerCauces, obtenerPublicoZonas, obtenerZonas } from "../services/api.js";

const COLOR_NIVEL = { alta: "#8e1b10", media: "#e8751a", baja: "#f2d94e" };
const COLOR_NIVEL_OTRO = "#6f8fb8";
const COLOR_TIPO = { inundacion: "#0b5c8e", deslizamiento: "#5b3a1a", incendio_forestal: "#a3150f" };
const DASH_TIPO = { inundacion: null, deslizamiento: "8 5", incendio_forestal: "2 5" };

const NOMBRE_TIPO = { inundacion: "Inundación", deslizamiento: "Deslizamiento", incendio_forestal: "Incendio forestal" };
const nombreTipo = (tipo) => NOMBRE_TIPO[tipo] ?? tipo ?? "Sin dato";
const nombreNivel = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");
const texto = (valor) => (valor === null || valor === undefined || valor === "" ? "Sin dato" : String(valor));
const colorNivel = (nivel) => COLOR_NIVEL[nivel] ?? COLOR_NIVEL_OTRO;
const clave = (zona, tipo, nivel) => `${zona ?? ""}|${tipo ?? ""}|${nivel ?? ""}`;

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

export function MapaCiudadano() {
  const contenedor = useRef(null);
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [aviso, setAviso] = useState("");
  const [conteos, setConteos] = useState(null);

  useEffect(() => {
    const preferencia = window.matchMedia("(prefers-reduced-motion: reduce)");
    const quieto = () => preferencia.matches;
    const movimiento = () => ({
      zoomAnimation: !quieto(), fadeAnimation: !quieto(), markerZoomAnimation: !quieto(), inertia: !quieto(),
    });
    const mapa = L.map(contenedor.current, { preferCanvas: true, ...movimiento() }).setView([4.6, -74.1], 11);
    const alCambiar = () => Object.assign(mapa.options, movimiento());
    preferencia.addEventListener("change", alCambiar);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      referrerPolicy: "strict-origin-when-cross-origin",
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">colaboradores de OpenStreetMap</a>',
    }).addTo(mapa);

    const observador = new ResizeObserver(() => mapa.invalidateSize());
    observador.observe(contenedor.current);

    let cancelado = false;
    const aborto = new AbortController();
    Promise.allSettled([
      obtenerZonas(aborto.signal), obtenerCauces(aborto.signal), obtenerPublicoZonas(aborto.signal),
    ]).then(([z, c, p]) => {
      if (cancelado) return;
      if (z.status !== "fulfilled") {
        setEstado("error");
        return;
      }
      const filas = p.status === "fulfilled" ? p.value : null;
      const porClave = new Map((filas ?? []).map((f) => [clave(f.id_zona, f.tipo_amenaza, f.nivel_amenaza), f]));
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
          const q = f.properties;
          const n = porClave.get(clave(q.id_zona, q.tipo_amenaza, q.nivel_amenaza));
          capa.bindPopup(() => popup(texto(q.nombre_zona ?? q.id_zona), [
            ["Zona", q.id_zona], ["Amenaza", nombreTipo(q.tipo_amenaza)], ["Nivel", nombreNivel(q.nivel_amenaza)],
            ["Inmuebles", n?.inmuebles], ["Personas", n?.personas], ["Hogares", n?.hogares],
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
      if (!filas) faltan.push("conteos por zona");

      L.control.layers(null, control, { collapsed: true }).addTo(mapa);
      const limites = zonas.getBounds();
      if (limites.isValid()) mapa.fitBounds(limites, { padding: [20, 20], animate: !quieto() });
      setConteos(filas);
      setAviso(faltan.length ? `No se pudieron cargar: ${faltan.join(", ")}.` : "");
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

  const filas = useMemo(() => conteos ?? [], [conteos]);

  return (
    <div className="ciudadano-mapa">
      <div className="mapa-marco ciudadano-marco">
        <div ref={contenedor} className="mapa-lienzo" role="region" aria-label="Mapa de zonas de amenaza" />
        {estado === "cargando" && <p className="mapa-estado" role="status">Cargando el mapa…</p>}
        {estado === "error" && (
          <p className="mapa-estado mapa-estado-error" role="alert">
            No se pudo cargar el mapa. Revisa tu conexión y vuelve a abrir la página.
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
      </div>

      <details className="mapa-tabla">
        <summary>Ver los datos del mapa en tabla</summary>
        {estado === "listo" && (
          <div className="mapa-tabla-scroll" tabIndex={0} role="region" aria-label="Tabla de datos por zona">
            <table>
              <caption>Inmuebles, personas y hogares por zona y nivel de amenaza (los conteos menores que 5 se muestran como «menos de 5»)</caption>
              <thead>
                <tr>
                  <th scope="col">Zona</th>
                  <th scope="col">Tipo de amenaza</th>
                  <th scope="col">Nivel</th>
                  <th scope="col">Inmuebles</th>
                  <th scope="col">Personas</th>
                  <th scope="col">Hogares</th>
                </tr>
              </thead>
              <tbody>
                {filas.map((f, n) => (
                  <tr key={n}>
                    <th scope="row">{texto(f.id_zona)}</th>
                    <td>{nombreTipo(f.tipo_amenaza)}</td>
                    <td>{nombreNivel(f.nivel_amenaza)}</td>
                    <td>{texto(f.inmuebles)}</td>
                    <td>{texto(f.personas)}</td>
                    <td>{texto(f.hogares)}</td>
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
