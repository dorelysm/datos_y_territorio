// Ayudas puras para la capa de eventos históricos y la concentración por zona (sin Leaflet ni React).

// Los 8 tipos del reto se agrupan en 3 familias, que son las que se colorean en el mapa.
export const FAMILIAS = [
  { id: "inundacion", nombre: "Inundación", tipos: ["Inundación", "Encharcamiento", "Arrastre por corriente"] },
  { id: "deslizamiento", nombre: "Deslizamiento", tipos: ["Deslizamiento", "Agrietamiento de viviendas", "Caída de muro"] },
  { id: "incendio_forestal", nombre: "Incendio forestal", tipos: ["Incendio de cobertura vegetal", "Incendio que alcanzó viviendas"] },
];
const OTRO = { id: "otro", nombre: "Otro" };

export const familiaDe = (tipo) => FAMILIAS.find((f) => f.tipos.includes(tipo)) ?? OTRO;

// Familias con los tipos que de verdad aparecen en los datos (los desconocidos van a "Otro").
export function gruposDeTipos(eventos) {
  const presentes = new Set(eventos.map((e) => e.properties.tipo_evento ?? "Sin dato"));
  const grupos = FAMILIAS.map((f) => ({ id: f.id, nombre: f.nombre, tipos: f.tipos.filter((t) => presentes.has(t)) }));
  const conocidos = new Set(FAMILIAS.flatMap((f) => f.tipos));
  grupos.push({ ...OTRO, tipos: [...presentes].filter((t) => !conocidos.has(t)) });
  return grupos.filter((g) => g.tipos.length > 0);
}

export const anioDe = (fecha) => {
  const anio = Number.parseInt(String(fecha ?? "").slice(0, 4), 10);
  return Number.isFinite(anio) ? anio : null;
};

export function rangoDeAnios(eventos) {
  const anios = eventos.map((e) => anioDe(e.properties.fecha)).filter((a) => a !== null);
  return anios.length ? [Math.min(...anios), Math.max(...anios)] : null;
}

// filtro = { tipos: Set, desde, hasta }; los eventos sin fecha solo se ven con el rango completo.
export function filtrarEventos(eventos, filtro, rango) {
  const completo = !rango || (filtro.desde <= rango[0] && filtro.hasta >= rango[1]);
  return eventos.filter((e) => {
    if (!filtro.tipos.has(e.properties.tipo_evento ?? "Sin dato")) return false;
    const anio = anioDe(e.properties.fecha);
    return anio === null ? Boolean(completo) : anio >= filtro.desde && anio <= filtro.hasta;
  });
}

export function contarPorZona(eventos) {
  const conteo = new Map();
  for (const e of eventos) conteo.set(e.properties.id_zona, (conteo.get(e.properties.id_zona) ?? 0) + 1);
  return conteo;
}

export const COLORES_CONCENTRACION = ["#f2f0f7", "#cbc9e2", "#9e9ac8", "#54278f"];

// Clases secuenciales según el máximo real: "0" y hasta tres tramos iguales; los tramos
// inalcanzables se omiten (con máximo 4 no hay una clase "5 o más"; con máximo 0 solo queda "0").
export function clasesConcentracion(maximo) {
  const etiqueta = (a, b) => (a === b ? `${a}` : `${a} a ${b}`);
  const clases = [{ min: 0, max: 0, etiqueta: "0" }];
  if (maximo >= 1) {
    const paso = Math.ceil(maximo / 3);
    for (let k = 0; k < 3; k += 1) {
      const min = k * paso + 1;
      const max = Math.min((k + 1) * paso, maximo);
      if (min <= max) clases.push({ min, max, etiqueta: etiqueta(min, max) });
    }
  }
  // El 0 es siempre el color más claro y el último tramo siempre el más oscuro.
  const tramos = clases.length - 1;
  return clases.map((c, n) => ({
    ...c,
    color: n === 0 ? COLORES_CONCENTRACION[0] : COLORES_CONCENTRACION[4 - tramos + n - 1],
  }));
}

export const colorConcentracion = (n, clases) => (clases.find((c) => n >= c.min && n <= c.max) ?? clases[clases.length - 1]).color;
