import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev server proxies the FastAPI backend so the browser only ever talks to one origin
// (needed for mic permissions on localhost and to avoid CORS on WebSockets).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
    },
  },
})
