// Memoria del navegador (localStorage). Nunca se guarda la contraseña.
const SESSION_KEY = "territorio.sesion";
const HISTORY_KEY = "territorio.inicios";
const HISTORY_LIMIT = 20;

function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}

function write(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

export const getSession = () => read(SESSION_KEY, null);
export const getLoginHistory = () => read(HISTORY_KEY, []);

export function saveSession(user) {
  const session = { user, loginAt: new Date().toISOString() };
  write(SESSION_KEY, session);

  const entry = { documento: user.documento, loginAt: session.loginAt };
  write(HISTORY_KEY, [...getLoginHistory(), entry].slice(-HISTORY_LIMIT));
}

export function clearSession() {
  localStorage.removeItem(SESSION_KEY);
}
