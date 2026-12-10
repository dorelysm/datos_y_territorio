// Pantalla de registro.
import { authForm } from "../components/authForm.js";
import { register } from "../services/api.js";

const fields = [
  { name: "nombre", label: "Nombre completo", autocomplete: "name" },
  { name: "contrasena", label: "Contraseña (mínimo 8)", type: "password", autocomplete: "new-password", minlength: 8 },
  { name: "documento", label: "Documento de identidad", inputmode: "numeric", pattern: "[0-9]{5,15}", title: "Entre 5 y 15 números" },
  { name: "direccion", label: "Dirección de residencia", autocomplete: "street-address" },
  { name: "postal", label: "Código postal", inputmode: "numeric", autocomplete: "postal-code", pattern: "[0-9]{4,10}", title: "Entre 4 y 10 números" },
];

export function registerLayout(onSuccess) {
  return authForm({
    title: "REGÍSTRATE",
    fields,
    submitText: "Crear cuenta",
    onSubmit: async (data) => onSuccess(await register(data)),
    switchText: "¿Ya tienes cuenta?",
    switchLink: { href: "#/ingreso", text: "Iniciar sesión" },
  });
}
