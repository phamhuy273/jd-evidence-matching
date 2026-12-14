import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const fromSource = (path) => fileURLToPath(new URL(`./src/${path}`, import.meta.url));

export default defineConfig({
  root: fromSource(""),
  esbuild: { jsx: "automatic" },
  build: {
    outDir: "../dist",
    emptyOutDir: true,
    rollupOptions: { input: [fromSource("index.html"), fromSource("landing.html"), fromSource("workspace.html")] },
  },
  server: {
    proxy: {
      "/api/v1": process.env.FRONTEND_API_TARGET || "http://localhost:8080",
    },
  },
});

