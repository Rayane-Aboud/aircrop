import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

// Where `npm run dev` sends API calls. Default: a backend on :8001.
// For the Docker Compose stack: API_PROXY=http://localhost:8080 npm run dev
const api = process.env.API_PROXY ?? 'http://localhost:8001'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': api,
      '/media': api,
    },
  },
})
