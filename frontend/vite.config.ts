import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Local development and preview proxy the API. In Compose, nginx does this instead.
const apiTarget = process.env.P15_API_TARGET || "http://127.0.0.1:8215";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/redoc"].map((path) => [path, apiTarget]),
);

export default defineConfig({
  plugins: [react()],
  server: { port: 5215, strictPort: true, proxy },
  preview: { port: 5215, strictPort: true, proxy },
});
