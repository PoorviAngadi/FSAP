import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Dev: npm run dev  -> http://localhost:5173/app/  (API calls proxied to the FastAPI server on :8000)
// Build: npm run build -> writes into ../backend/app/web_dist, served by FastAPI at /app
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  build: { outDir: "../backend/app/web_dist", emptyOutDir: true, chunkSizeWarningLimit: 1000 },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
