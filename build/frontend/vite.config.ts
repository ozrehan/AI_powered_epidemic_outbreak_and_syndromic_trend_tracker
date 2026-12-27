import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Minimal typing for process.env so `tsc` passes without adding
// @types/node (the project has no Node types installed).
declare const process: { env: Record<string, string | undefined> }

// The FastAPI backend (Day 4) runs on port 8000. The browser cannot
// call it directly from port 5173 (different origin, no CORS on the
// backend), so /api is proxied to it. That is why the dashboard must
// be run with `npm run dev`, not by opening the built files directly.
//
// The proxy target can be overridden with VITE_API_PROXY_TARGET.
// In Docker the backend is the `backend` container, not localhost,
// so build/docker-compose.yml sets it to http://backend:8000.
// On a laptop without Docker the default below is used, so local
// dev is unchanged.
const proxy = {
  '/api': {
    target: process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (path: string) => path.replace(/^\/api/, ''),
  },
}

export default defineConfig({
  plugins: [react()],
  resolve: {
    // shadcn/ui components import "@/lib/utils" and "@/components/ui/*".
    // Windows-safe alias (no @types/node in this project, so no
    // node:url / node:path import — tsc would fail on it).
    // The old code used new URL('./src', import.meta.url).pathname
    // directly. On Windows that gives "/C:/Users/..." — a path Vite
    // cannot resolve — so every "@/..." import failed with
    // "Failed to resolve import @/lib/utils". It also leaves spaces
    // percent-encoded (%20), and this repo lives under
    // "C:/Users/VAISHNAVI GANDEWAR/...", so both fixes are needed:
    // decodeURIComponent() for spaces, then strip the leading slash
    // before a Windows drive letter. On Linux/macOS the path is
    // already correct and the replace is a no-op.
    alias: {
      '@': decodeURIComponent(new URL('./src', import.meta.url).pathname).replace(
        /^\/([A-Za-z]:)/,
        '$1',
      ),
    },
  },
  server: {
    port: 5173,
    proxy,
  },
  preview: {
    port: 5173,
    proxy,
  },
})
