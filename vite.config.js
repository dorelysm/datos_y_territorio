import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./assets/js", import.meta.url)) } },
  // El código compilado va a dist/build para no chocar con la carpeta assets/.
  build: { assetsDir: "build" },
});
