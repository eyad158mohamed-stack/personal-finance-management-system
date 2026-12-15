/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// The dev server and `vite preview` proxy /api and /health to the backend, so local work
// needs no CORS change. A deployed build calls VITE_API_BASE_URL directly instead.
const backend = process.env.PFMS_DEV_BACKEND ?? "http://127.0.0.1:8000";
const proxy = { "/api": backend, "/health": backend };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, strictPort: true, proxy },
  preview: { port: 4173, strictPort: true, proxy },
  build: { sourcemap: false },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    env: { VITE_API_BASE_URL: "http://localhost:3000" },
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/test/**", "src/**/*.test.*", "src/main.tsx"],
      // Floor against regressions; pages are mostly covered by the Playwright journey instead.
      thresholds: { lines: 40, statements: 40 },
    },
  },
});
