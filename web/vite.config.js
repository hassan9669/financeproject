import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // The backend only allows this origin (CORS_ORIGINS), so a dev server that quietly moved to 5174 would fail every
  // request. Exit with "port in use" instead, so a leftover dev server is obvious.
  server: { port: 5173, strictPort: true },
})
