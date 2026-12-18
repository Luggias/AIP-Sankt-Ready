import path from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// D-3: page tests for the onboarding (FR-21, FR-25). jsdom stands in for the browser, and fetch is
// replaced per test (src/test/server.ts), so no backend runs.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test/setup.ts'],
    restoreMocks: true,
    unstubGlobals: true, // the fake fetch of one test never answers the next
  },
})
