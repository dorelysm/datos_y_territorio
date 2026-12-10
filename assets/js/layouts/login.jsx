// Pantalla de inicio de sesión. Las cuentas de funcionarios las crea el administrador; las personas naturales
// pueden crear su propia cuenta de ciudadano.
import { useState } from "react";
import { AuthForm } from "../components/authForm.jsx";
import { RegistroCiudadano } from "../components/registroCiudadano.jsx";
import { login } from "../services/api.js";

const fields = [
  { name: "username", label: "Usuario", autoComplete: "username", maxLength: 60 },
  { name: "password", label: "Contraseña", type: "password", autoComplete: "current-password", maxLength: 256 },
];

export function LoginLayout({ draft, message, starring, onSuccess }) {
  const [registro, setRegistro] = useState(false);
  return (
    <div className="login-pila">
    <AuthForm
      title="INGRESA"
      fields={fields}
      draft={draft}
      message={message}
      starring={starring}
      submitText="Iniciar sesión"
      onSubmit={async (data) => onSuccess(await login(data))}
    />
    <p className="enlace-ciudadano">
      <a href="#/ciudadano">Consultar el riesgo de mi zona sin iniciar sesión</a>
    </p>
    <p className="enlace-ciudadano">
      <button type="button" className="ciudadano-enlace-boton" aria-expanded={registro}
        onClick={() => setRegistro((v) => !v)}>
        Crear cuenta (persona natural)
      </button>
    </p>
    {registro && <RegistroCiudadano onRegistrado={onSuccess} />}
    </div>
  );
}
