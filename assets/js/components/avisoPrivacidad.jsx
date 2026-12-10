// Aviso de privacidad (NFR-016, Ley 1581 de 2012): texto, enlace que lo abre y puerta de aceptación.
import { useRef, useState } from "react";
import { aceptarAviso } from "../services/api.js";

export function TextoAviso() {
  return (
    <div className="aviso-texto">
      <h2>Aviso de privacidad</h2>
      <h3>Responsable</h3>
      <p>
        Equipo Territorio Previene, prototipo del hackatón Ciudades Inteligentes; en un despliegue real, la entidad
        distrital a cargo de la gestión del riesgo.
      </p>
      <h3>Finalidad</h3>
      <p>Priorizar la prevención del riesgo por zona.</p>
      <h3>Datos tratados</h3>
      <ul>
        <li>Inmuebles y hogares, con los datos personales cifrados.</li>
        <li>
          La vista ciudadana solo muestra agregados por zona y barrio; los conteos menores que 5 se muestran como
          «menos de 5».
        </li>
        <li>
          Las consultas por dirección: la aplicación no guarda el texto escrito, solo una huella. La dirección viaja
          en la dirección de la petición (URL) y puede aparecer en los registros de acceso del servidor.
        </li>
        <li>
          La dirección IP de cada consulta se registra para limitar a 20 consultas por hora y para la bitácora de
          auditoría.
        </li>
        <li>
          Las cuentas de ciudadano guardan el usuario, la clave cifrada (solo su hash), el barrio, la preferencia de
          alertas y las alertas simuladas recibidas. No se envía nada por SMS ni por correo: las alertas solo se ven
          dentro de la aplicación.
        </li>
        <li>Los mosaicos del mapa se cargan desde OpenStreetMap, que recibe la dirección IP de quien visita.</li>
      </ul>
      <h3>Conservación</h3>
      <p>Conservación: mientras dure el prototipo del hackatón.</p>
      <h3>Tus derechos</h3>
      <p>
        Puedes consultar, corregir o pedir la supresión de tus datos a través del canal de atención del responsable.
      </p>
    </div>
  );
}

// Botón que abre el aviso en un diálogo nativo (Esc lo cierra; el foco queda dentro mientras está abierto).
export function EnlaceAviso({ texto = "Aviso de privacidad" }) {
  const dialogo = useRef(null);
  return (
    <>
      <button type="button" className="aviso-enlace" onClick={() => dialogo.current?.showModal()}>
        {texto}
      </button>
      <dialog ref={dialogo} className="aviso-dialogo" aria-label="Aviso de privacidad">
        <TextoAviso />
        <button type="button" className="boton" onClick={() => dialogo.current?.close()}>Cerrar</button>
      </dialog>
    </>
  );
}

// Muestra el aviso y no deja ver el contenido hasta que la persona lo acepta.
export function PuertaAviso({ user, onAceptado, children }) {
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  if (user.aviso_aceptado_en) return children;

  async function aceptar() {
    setError("");
    setSending(true);
    try {
      const actualizado = await aceptarAviso();
      onAceptado({ ...user, aviso_aceptado_en: actualizado.aviso_aceptado_en });
    } catch (problem) {
      setError(problem.message);
      setSending(false);
    }
  }

  return (
    <div className="aviso-puerta">
      <TextoAviso />
      <p className="error" role="alert">{error}</p>
      <button type="button" className="boton" onClick={aceptar} disabled={sending}>
        Acepto el aviso de privacidad
      </button>
    </div>
  );
}
