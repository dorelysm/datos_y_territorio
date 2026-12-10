// Servidor local: entrega la página compilada y guarda en data/users.json.
import { createServer } from "node:http";
import { randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname, extname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = dirname(fileURLToPath(import.meta.url));
const ASSETS = join(ROOT, "assets") + sep;
const DIST = join(ROOT, "dist"); // lo genera "vite build"
const BUILD = join(DIST, "build") + sep;
const DATA_FILE = process.env.DATA_FILE || join(ROOT, "data", "users.json");
const PORT = process.env.PORT || 3000;
// Cuenta de administrador para la demo. Cambia la clave con la variable ADMIN_PASSWORD.
const ADMIN_USER = "admin";
const ADMIN_PASSWORD = process.env.ADMIN_PASSWORD || "admin123";

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".png": "image/png",
  ".otf": "font/otf",
};

// ===== Base de datos en un archivo JSON =====
function readDatabase() {
  if (!existsSync(DATA_FILE)) return { users: [], logins: [] };
  return JSON.parse(readFileSync(DATA_FILE, "utf8"));
}

function saveDatabase(database) {
  mkdirSync(dirname(DATA_FILE), { recursive: true });
  // Se escribe en un archivo temporal para no dejar el JSON a medias.
  writeFileSync(`${DATA_FILE}.tmp`, JSON.stringify(database, null, 2));
  renameSync(`${DATA_FILE}.tmp`, DATA_FILE);
}

// ===== Contraseñas: solo se guarda el hash (scrypt con sal aleatoria) =====
function hashPassword(password, salt = randomBytes(16).toString("hex")) {
  // normalize() hace que una tilde escrita en distintos teclados dé el mismo hash.
  const hash = scryptSync(password.normalize("NFC"), salt, 64).toString("hex");
  return `${salt}:${hash}`;
}

function passwordMatches(password, stored) {
  const salt = stored.split(":")[0];
  return timingSafeEqual(Buffer.from(hashPassword(password, salt)), Buffer.from(stored));
}

// ===== Registro e inicio de sesión =====
class RequestError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const text = (value) => (typeof value === "string" ? value.trim() : "");
const publicUser = ({ nombre, documento }) => ({ nombre, documento });

function addLogin(database, documento) {
  database.logins.push({ documento, fecha: new Date().toISOString() });
}

function register(body) {
  const user = {
    nombre: text(body.nombre),
    documento: text(body.documento),
    direccion: text(body.direccion),
    postal: text(body.postal),
  };
  const password = typeof body.contrasena === "string" ? body.contrasena : "";

  if (Object.values(user).some((value) => !value)) throw new RequestError(400, "Completa todos los campos.");
  if (!/^\d{5,15}$/.test(user.documento)) throw new RequestError(400, "El documento debe tener entre 5 y 15 números.");
  if (!/^\d{4,10}$/.test(user.postal)) throw new RequestError(400, "El código postal debe tener entre 4 y 10 números.");
  if (password.length < 8) throw new RequestError(400, "La contraseña debe tener al menos 8 caracteres.");

  const database = readDatabase();
  if (database.users.some((saved) => saved.documento === user.documento)) {
    throw new RequestError(409, "Ya existe una cuenta con ese documento.");
  }

  database.users.push({ ...user, passwordHash: hashPassword(password), creado: new Date().toISOString() });
  addLogin(database, user.documento);
  saveDatabase(database);
  return publicUser(user);
}

function login(body) {
  // El registro solo admite documentos numéricos, así que nadie puede crear otro "admin".
  if (text(body.documento) === ADMIN_USER && body.contrasena === ADMIN_PASSWORD) {
    return { nombre: "Administrador", documento: ADMIN_USER, rol: "admin" };
  }

  const database = readDatabase();
  const user = database.users.find((saved) => saved.documento === text(body.documento));

  // Mismo mensaje en ambos casos para no revelar si la cuenta existe.
  if (!user || typeof body.contrasena !== "string" || !passwordMatches(body.contrasena, user.passwordHash)) {
    throw new RequestError(401, "Documento o contraseña incorrectos.");
  }

  addLogin(database, user.documento);
  saveDatabase(database);
  return publicUser(user);
}

const API = { "/api/register": register, "/api/login": login };

// ===== HTTP =====
async function readBody(request) {
  if (!request.headers["content-type"]?.startsWith("application/json")) {
    throw new RequestError(415, "Se esperaba JSON.");
  }
  let raw = "";
  for await (const chunk of request) {
    raw += chunk;
    if (raw.length > 10_000) throw new RequestError(413, "Datos demasiado grandes.");
  }
  try {
    return JSON.parse(raw) ?? {};
  } catch {
    throw new RequestError(400, "JSON inválido.");
  }
}

function sendJson(response, status, data) {
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(data));
}

// Solo se publican index.html, assets/ y el código compilado; data/ nunca se expone.
// Cualquier otra dirección recibe index.html con estado 404 para mostrar la página de error.
function sendFile(response, pathname) {
  const isHome = pathname === "/" || pathname === "/index.html";
  let file = resolve(pathname.startsWith("/build/") ? DIST : ROOT, `.${pathname}`);
  let status = 200;
  let content;
  try {
    if (!file.startsWith(ASSETS) && !file.startsWith(BUILD)) throw new Error("archivo no público");
    content = readFileSync(file);
  } catch {
    file = join(DIST, "index.html");
    content = readFileSync(file);
    if (!isHome) status = 404;
  }
  response.writeHead(status, {
    "Content-Type": MIME_TYPES[extname(file)] || "application/octet-stream",
    "Cache-Control": "no-cache",
  });
  response.end(content);
}

const server = createServer(async (request, response) => {
  try {
    const { pathname } = new URL(request.url, "http://localhost");
    if (request.method === "POST" && Object.hasOwn(API, pathname)) {
      const user = API[pathname](await readBody(request));
      sendJson(response, 200, { user });
    } else {
      sendFile(response, decodeURIComponent(pathname));
    }
  } catch (error) {
    if (!(error instanceof RequestError)) console.error(error);
    sendJson(response, error.status || 500, {
      error: error instanceof RequestError ? error.message : "Error del servidor.",
    });
  }
});

server.listen(PORT, "127.0.0.1", () => console.log(`Abre http://localhost:${PORT}`));
