// Pantalla de inicio de sesión.
import { authForm } from "../components/authForm.js";
import { login } from "../services/api.js";

const fields = [
  { name: "documento", label: "Documento de identidad", inputmode: "numeric", autocomplete: "username" },
  { name: "contrasena", label: "Contraseña", type: "password", autocomplete: "current-password" },
];

export function loginLayout(onSuccess) {
  return authForm({
    title: "INGRESA",
    fields,
    submitText: "Iniciar sesión",
    onSubmit: async (data) => onSuccess(await login(data)),
    switchText: "¿No tienes cuenta?",
    switchLink: { href: "#/registro", text: "Registrarme" },
  });
}
