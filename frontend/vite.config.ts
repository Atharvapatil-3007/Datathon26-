import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

const BACKEND = "http://127.0.0.1:8000";

/**
 * When the backend is not running, Vite's proxy otherwise replies with an
 * empty HTTP 500 — indistinguishable from a real server crash. Reply with a
 * 502 and a clear message in the backend's error envelope instead.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function reportBackendDown(proxy: any) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  proxy.on("error", (err: NodeJS.ErrnoException, _req: unknown, res: any) => {
    if (!res || typeof res.writeHead !== "function" || res.headersSent) return;
    res.writeHead(502, { "Content-Type": "application/json" });
    res.end(
      JSON.stringify({
        error: {
          code: "BACKEND_UNREACHABLE",
          message: `Backend is not reachable at ${BACKEND} (${err.code ?? err.message}). Start it with: cd backend; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`,
        },
      }),
    );
  });
}

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    // Proxy API calls to the FastAPI backend so we never hit CORS in dev.
    // Use 127.0.0.1 (not "localhost"): uvicorn binds IPv4 only, and Node may
    // resolve "localhost" to ::1 first, which gets ECONNREFUSED.
    proxy: {
      "/api": { target: BACKEND, changeOrigin: true, configure: reportBackendDown },
      "/health": { target: BACKEND, changeOrigin: true, configure: reportBackendDown },
    },
  },
});
