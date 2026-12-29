import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: path.resolve(import.meta.dirname, '../backend/app/static'),
    emptyOutDir: true,
  },
  server: {
    port: 3000,
    proxy: {
      '/api/v1': {
        target: process.env.LARA_DEV_SERVER || 'http://127.0.0.1:8000',
        changeOrigin: false,
      },
    },
  },
  // @ts-expect-error Vitest config option
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
  },
})
