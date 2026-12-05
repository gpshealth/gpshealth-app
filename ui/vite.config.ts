import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The dev server forwards /api and /geoserver, so the browser talks to a single origin
// and no CORS setup is needed. In compose these targets point at the service names.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://localhost:8000";
const geoserverTarget = process.env.GEOSERVER_PROXY_TARGET ?? "http://localhost:8080";

export default defineConfig({
  plugins: [react()],
  // MapLibre's worker is an ES module; build it as one.
  worker: { format: "es" },
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": apiTarget,
      "/geoserver": geoserverTarget,
    },
  },
});
