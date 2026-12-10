// Pantalla de inicio de sesión.
import { AuthForm } from "../components/authForm.jsx";
import { login } from "../services/api.js";

const fields = [
  { name: "documento", label: "Documento o usuario", autoComplete: "username" },
  { name: "contrasena", label: "Contraseña", type: "password", autoComplete: "current-password" },
];

export function LoginLayout({ draft, starring, onSuccess }) {
  return (
    <AuthForm
      title="INGRESA"
      fields={fields}
      draft={draft}
      starring={starring}
      submitText="Iniciar sesión"
      onSubmit={async (data) => onSuccess(await login(data))}
      switchText="¿No tienes cuenta?"
      switchLink={{ href: "#/registro", text: "Registrarme" }}
    />
  );
}
