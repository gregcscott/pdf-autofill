import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In docker-compose the API is reachable as http://api:8000; on the host it's localhost.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": apiTarget },
  },
});
