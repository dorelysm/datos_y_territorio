// Pantalla de registro.
import { AuthForm } from "../components/authForm.jsx";
import { register } from "../services/api.js";

const fields = [
  { name: "nombre", label: "Nombre completo", autoComplete: "name" },
  { name: "contrasena", label: "Contraseña (mínimo 8)", type: "password", autoComplete: "new-password", minLength: 8 },
  { name: "documento", label: "Documento de identidad", inputMode: "numeric", pattern: "[0-9]{5,15}", title: "Entre 5 y 15 números" },
  { name: "direccion", label: "Dirección de residencia", autoComplete: "street-address" },
  { name: "postal", label: "Código postal", inputMode: "numeric", autoComplete: "postal-code", pattern: "[0-9]{4,10}", title: "Entre 4 y 10 números" },
];

export function RegisterLayout({ draft, onSuccess }) {
  return (
    <AuthForm
      title="REGÍSTRATE"
      fields={fields}
      draft={draft}
      submitText="Crear cuenta"
      onSubmit={async (data) => onSuccess(await register(data))}
      switchText="¿Ya tienes cuenta?"
      switchLink={{ href: "#/ingreso", text: "Iniciar sesión" }}
    />
  );
}
