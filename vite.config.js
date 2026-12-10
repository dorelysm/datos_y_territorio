import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath } from "node:url";

// `npm run build` deja la interfaz en dist/: index.html, dist/assets/*.js|css con hash
// y dist/assets/images/* (copiadas de public/assets/images). FastAPI sirve esa carpeta.
export default defineConfig({
  base: "/",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./assets/js", import.meta.url)) } },
  publicDir: "public",
  build: { outDir: "dist", assetsDir: "assets", emptyOutDir: true },
  server: {
    // En desarrollo (`npm run dev`) las llamadas a la API van a uvicorn.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
