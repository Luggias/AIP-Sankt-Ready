import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  build: {
    // Two pages: the app, and the video call (ADR-0006), whose Zoom code and styles stay apart.
    rollupOptions: {
      input: {
        main: path.resolve(import.meta.dirname, 'index.html'),
        call: path.resolve(import.meta.dirname, 'call.html'),
      },
    },
  },
  server: {
    // FastAPI runs on :8000 (uvicorn app.main:app --reload); same-origin cookies via proxy.
    // SANKT_API: another port, when :8000 is taken (e.g. a second checkout running at the same time)
    proxy: { '/api': process.env.SANKT_API ?? 'http://localhost:8000' },
  },
})
