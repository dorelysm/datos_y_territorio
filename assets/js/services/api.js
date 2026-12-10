// Comunicación con el servidor local, que guarda los datos en data/users.json.
async function post(url, data) {
  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
  } catch {
    throw new Error("No hay conexión con el servidor. Ejecuta: npm start");
  }

  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || "Ocurrió un error. Intenta de nuevo.");
  return body.user;
}

export const register = (data) => post("/api/register", data);
export const login = (data) => post("/api/login", data);
