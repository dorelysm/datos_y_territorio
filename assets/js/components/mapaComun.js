// Colores, nombres y formato de texto compartidos por el mapa, la leyenda y las tablas del panel.
export const COLOR_NIVEL = { alta: "#8e1b10", media: "#e8751a", baja: "#f2d94e" };
export const COLOR_NIVEL_OTRO = "#6f8fb8";
export const COLOR_TIPO = { inundacion: "#0b5c8e", deslizamiento: "#5b3a1a", incendio_forestal: "#a3150f" };
export const DASH_TIPO = { inundacion: null, deslizamiento: "8 5", incendio_forestal: "2 5" };
export const COLOR_ESTADO = { Bueno: "#12806f", Regular: "#f2c14e", Malo: "#3b0a5e" };
export const COLOR_ESTADO_OTRO = "#555555";
export const COLOR_FAMILIA = { ...COLOR_TIPO, otro: "#333333" };

const NOMBRE_TIPO = { inundacion: "Inundación", deslizamiento: "Deslizamiento", incendio_forestal: "Incendio forestal" };
export const nombreTipo = (tipo) => NOMBRE_TIPO[tipo] ?? tipo ?? "Sin dato";
export const nombreNivel = (nivel) => (nivel ? nivel.charAt(0).toUpperCase() + nivel.slice(1) : "Sin dato");
export const texto = (valor) => (valor === null || valor === undefined || valor === "" ? "Sin dato" : String(valor));

export const colorNivel = (nivel) => COLOR_NIVEL[nivel] ?? COLOR_NIVEL_OTRO;
export const colorEstado = (estado) => COLOR_ESTADO[estado] ?? COLOR_ESTADO_OTRO;

// Nombres de las capas, tal como se muestran en el panel.
export const CAPA_ZONAS = "Zonas de amenaza";
export const CAPA_CAUCES = "Cauces";
export const CAPA_INMUEBLES = "Inmuebles";
export const CAPA_EVENTOS = "Eventos históricos";
export const CAPA_CONCENTRACION = "Concentración de eventos por zona";
