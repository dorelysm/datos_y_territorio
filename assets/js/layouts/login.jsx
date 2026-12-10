// Pantalla de inicio de sesión. No hay registro público: las cuentas las crea el administrador.
import { AuthForm } from "../components/authForm.jsx";
import { login } from "../services/api.js";

const fields = [
  { name: "username", label: "Usuario", autoComplete: "username", maxLength: 60 },
  { name: "password", label: "Contraseña", type: "password", autoComplete: "current-password", maxLength: 256 },
];

export function LoginLayout({ draft, message, starring, onSuccess }) {
  return (
    <AuthForm
      title="INGRESA"
      fields={fields}
      draft={draft}
      message={message}
      starring={starring}
      submitText="Iniciar sesión"
      onSubmit={async (data) => onSuccess(await login(data))}
    />
  );
}
