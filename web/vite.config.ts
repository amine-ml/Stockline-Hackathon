import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// P1's API runs on :8000. The dev server forwards these paths to it, so the browser
// only talks to Vite (no CORS setup needed on the API side).
const API = process.env.API_URL ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': API,
      '/media': API,
    },
  },
})
