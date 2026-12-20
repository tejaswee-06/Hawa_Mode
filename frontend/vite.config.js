import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development (npm run dev) the API is proxied to the backend on port 8000, so the app
// can keep calling the same-origin /api path it uses in production.
export default defineConfig({
  plugins: [react()],
  // absolute base: the app uses client-side routes like /app/routes
  base: '/',
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } },
  },
  build: { chunkSizeWarningLimit: 800 },
})
