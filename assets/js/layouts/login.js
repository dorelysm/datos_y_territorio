// Pantalla de inicio de sesión. Las cuentas las crea el administrador.
import { authForm } from "../components/authForm.js";
import { login } from "../services/api.js";

const fields = [
  { name: "username", label: "Usuario", autocomplete: "username", maxlength: 60 },
  { name: "password", label: "Contraseña", type: "password", autocomplete: "current-password", maxlength: 256 },
];

export function loginLayout(onSuccess) {
  return authForm({
    title: "INGRESA",
    fields,
    submitText: "Iniciar sesión",
    onSubmit: async (data) => onSuccess(await login(data)),
  });
}
