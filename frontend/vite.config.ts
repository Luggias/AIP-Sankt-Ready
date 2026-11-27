import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    // FastAPI runs on :8000 (uvicorn app.main:app --reload); same-origin cookies via proxy.
    proxy: { '/api': 'http://localhost:8000' },
  },
})
