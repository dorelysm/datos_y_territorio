// Prioridad (analista y administrador): inmuebles ordenados por riesgo (posición 1 = el más alto), con filtros,
// paginación en el servidor y exportación a CSV de la lista filtrada. Solo atributos del inmueble y del modelo:
// nunca datos de hogares. «Ver ficha» abre la ficha del inmueble.
import { useEffect, useRef, useState } from "react";
import { listarInmuebles, obtenerFiltrosInmuebles } from "../services/api.js";
import { nombreTipo, texto } from "./mapaComun.js";
import { InsigniaNivel, formatoNumero, nombreRiesgo } from "./riesgoComun.jsx";

const POR_PAGINA = 25;
const VACIO = { localidad: "", barrio: "", id_zona: "", tipo_amenaza: "", nivel_riesgo: "" };

// Una celda que empiece con = + - @ se podría interpretar como fórmula al abrir el CSV en una hoja de cálculo.
const celdaCsv = (v) => {
  let t = v === null || v === undefined ? "" : String(v);
  if (/^[=+\-@\t\r]/.test(t)) t = `'${t}`;
  return `"${t.replaceAll('"', '""')}"`;
};

const COLUMNAS_CSV = [
  ["posicion", "Posición"], ["id_inmueble", "Inmueble"], ["direccion_aprox", "Dirección aproximada"], ["barrio", "Barrio"],
  ["localidad", "Localidad"], ["id_zona", "Zona"], ["tipo_amenaza", "Tipo de amenaza"], ["puntaje", "Puntaje"],
  ["nivel_riesgo", "Nivel"], ["medida", "Medida del plan"],
];

function Selector({ id, etiqueta, valor, opciones, onChange, formato = (v) => v }) {
  return (
    <div className="vista-campo">
      <label htmlFor={id}>{etiqueta}</label>
      <select id={id} value={valor} onChange={(e) => onChange(e.target.value)}>
        <option value="">Todas</option>
        {opciones.map((o) => <option key={o} value={o}>{formato(o)}</option>)}
      </select>
    </div>
  );
}

export function ListaPriorizada({ onFicha, zonaInicial = "" }) {
  const [opciones, setOpciones] = useState({ localidades: [], barrios: [], zonas: [], tipos_amenaza: [], niveles_riesgo: [] });
  const [filtros, setFiltros] = useState({ ...VACIO, id_zona: zonaInicial });
  const [busqueda, setBusqueda] = useState("");
  const [q, setQ] = useState("");
  const [pagina, setPagina] = useState(0);
  const [datos, setDatos] = useState(null); // { total, items }
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [error, setError] = useState("");
  const [exportando, setExportando] = useState(false);
  const [aviso, setAviso] = useState("");
  const consulta = useRef({});

  useEffect(() => {
    const control = new AbortController();
    obtenerFiltrosInmuebles(control.signal).then(setOpciones).catch(() => {});
    return () => control.abort();
  }, []);

  // Una zona elegida desde otra vista (re)inicia el filtro de zona.
  useEffect(() => {
    if (!zonaInicial) return;
    setFiltros((previos) => (previos.id_zona === zonaInicial ? previos : { ...previos, id_zona: zonaInicial }));
    setPagina(0);
  }, [zonaInicial]);

  // El texto libre se aplica 300 ms después de dejar de escribir.
  useEffect(() => {
    const t = setTimeout(() => {
      setQ(busqueda.trim());
      setPagina(0);
    }, 300);
    return () => clearTimeout(t);
  }, [busqueda]);

  consulta.current = { ...filtros, q, orden: "posicion" };

  useEffect(() => {
    const control = new AbortController();
    setEstado("cargando");
    listarInmuebles({ ...filtros, q, orden: "posicion", limit: POR_PAGINA, offset: pagina * POR_PAGINA }, control.signal)
      .then((r) => {
        setDatos(r);
        setError("");
        setEstado("listo");
      })
      .catch((problem) => {
        if (problem.name === "AbortError") return;
        setError(problem.message);
        setEstado("error");
      });
    return () => control.abort();
  }, [filtros, q, pagina]);

  const cambiar = (clave) => (valor) => {
    setFiltros((previos) => ({ ...previos, [clave]: valor }));
    setPagina(0);
  };
  const limpiar = () => {
    setFiltros(VACIO);
    setBusqueda("");
    setQ("");
    setPagina(0);
  };

  async function exportar() {
    setExportando(true);
    setAviso("");
    try {
      const filas = [];
      for (let desde = 0; ; desde += 500) {
        const r = await listarInmuebles({ ...consulta.current, limit: 500, offset: desde });
        filas.push(...r.items);
        if (filas.length >= r.total || r.items.length === 0) break;
      }
      const lineas = [COLUMNAS_CSV.map(([, t]) => celdaCsv(t)).join(",")];
      for (const f of filas) lineas.push(COLUMNAS_CSV.map(([c]) => celdaCsv(f[c])).join(","));
      const blob = new Blob(["﻿", lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = "inmuebles_priorizados.csv";
      document.body.appendChild(enlace);
      enlace.click();
      enlace.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setAviso(`Se exportaron ${filas.length} inmuebles.`);
    } catch (problem) {
      setAviso(problem.message);
    } finally {
      setExportando(false);
    }
  }

  const total = datos?.total ?? 0;
  const items = datos?.items ?? [];
  const sinResultados = estado === "listo" && items.length > 0 && items.every((i) => i.puntaje === null);
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA));
  const hayFiltros = Object.values(filtros).some(Boolean) || busqueda !== "";

  return (
    <div className="vista">
      <section className="vista-tarjeta" aria-labelledby="prio-titulo">
        <h2 id="prio-titulo">Prioridad de inmuebles</h2>
        <p className="vista-nota">
          Ordenados del mayor al menor riesgo. La posición 1 es el inmueble con el puntaje más alto.
        </p>
        <form className="vista-filtros" role="search" aria-label="Filtros de la lista" onSubmit={(e) => e.preventDefault()}>
          <Selector id="prio-localidad" etiqueta="Localidad" valor={filtros.localidad} opciones={opciones.localidades}
            onChange={cambiar("localidad")} />
          <Selector id="prio-barrio" etiqueta="Barrio" valor={filtros.barrio} opciones={opciones.barrios} onChange={cambiar("barrio")} />
          <Selector id="prio-zona" etiqueta="Zona" valor={filtros.id_zona} opciones={opciones.zonas} onChange={cambiar("id_zona")} />
          <Selector id="prio-tipo" etiqueta="Tipo de amenaza" valor={filtros.tipo_amenaza} opciones={opciones.tipos_amenaza}
            onChange={cambiar("tipo_amenaza")} formato={nombreTipo} />
          <Selector id="prio-nivel" etiqueta="Nivel de riesgo" valor={filtros.nivel_riesgo} opciones={opciones.niveles_riesgo}
            onChange={cambiar("nivel_riesgo")} formato={nombreRiesgo} />
          <div className="vista-campo vista-campo-texto">
            <label htmlFor="prio-q">Dirección</label>
            <input id="prio-q" type="search" value={busqueda} maxLength={100} placeholder="Buscar en la dirección"
              autoComplete="off" onChange={(e) => setBusqueda(e.target.value)} />
          </div>
          <div className="vista-acciones">
            <button type="button" className="boton" onClick={limpiar} disabled={!hayFiltros}>Limpiar filtros</button>
            <button type="button" className="boton" onClick={exportar} disabled={exportando || total === 0}>
              {exportando ? "Exportando…" : "Exportar CSV"}
            </button>
          </div>
        </form>
        <p className="vista-conteo" role="status">
          {estado === "error" ? "" : estado === "cargando" && !datos ? "Cargando…"
            : `${formatoNumero(total)} ${total === 1 ? "inmueble" : "inmuebles"}${hayFiltros ? " con estos filtros" : ""}`}
          {aviso && <span className="vista-aviso"> · {aviso}</span>}
        </p>
        {estado === "error" && <p className="vista-error" role="alert">{error || "No se pudo cargar la lista."}</p>}
        {sinResultados && (
          <p className="vista-error" role="alert">
            Los resultados del modelo no están disponibles o están desactualizados; el orden y los puntajes aparecen cuando se recalculen.
          </p>
        )}

        <div className="vista-scroll" tabIndex={0} role="region" aria-label="Tabla de inmuebles priorizados" aria-busy={estado === "cargando"}>
          <table className="vista-tabla">
            <caption className="usuarios-oculto">Inmuebles ordenados por posición de riesgo</caption>
            <thead>
              <tr>
                <th scope="col" aria-sort="ascending">Posición</th>
                <th scope="col">Dirección aproximada</th>
                <th scope="col">Barrio</th>
                <th scope="col">Zona</th>
                <th scope="col">Amenaza</th>
                <th scope="col" className="num">Puntaje</th>
                <th scope="col">Nivel</th>
                <th scope="col">Medida del plan</th>
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id_inmueble}>
                  <td className="num">{i.posicion ?? "—"}</td>
                  <th scope="row">
                    <button type="button" className="vista-enlace" onClick={(e) => onFicha(i.id_inmueble, e.currentTarget)}
                      aria-label={`Ver ficha del inmueble ${i.id_inmueble}, ${texto(i.direccion_aprox)}`}>
                      {texto(i.direccion_aprox)}
                    </button>
                  </th>
                  <td>{texto(i.barrio)}</td>
                  <td>{texto(i.id_zona)}</td>
                  <td>{nombreTipo(i.tipo_amenaza)}</td>
                  <td className="num">{i.puntaje === null || i.puntaje === undefined ? "—" : formatoNumero(i.puntaje)}</td>
                  <td>{i.nivel_riesgo ? <InsigniaNivel nivel={i.nivel_riesgo} /> : "—"}</td>
                  <td>{i.medida ?? "—"}</td>
                </tr>
              ))}
              {estado === "listo" && items.length === 0 && (
                <tr><td colSpan={8}>Ningún inmueble coincide con los filtros.</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <nav className="vista-paginas" aria-label="Páginas de la lista">
          <button type="button" className="boton" disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Anterior</button>
          <span>Página {pagina + 1} de {paginas}</span>
          <button type="button" className="boton" disabled={pagina + 1 >= paginas} onClick={() => setPagina(pagina + 1)}>Siguiente</button>
        </nav>
      </section>
    </div>
  );
}
