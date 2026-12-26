import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// `--mode public` builds the public site: another entry file, and its own API under /api on the same address
const publicEntry = {
  name: 'public-entry',
  transformIndexHtml: { order: 'pre', handler: (html) => html.replace('/src/main.jsx', '/src/public/main.jsx') },
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const isPublic = mode === 'public'
  if (isPublic) process.env.VITE_API_URL ??= '/api'
  return {
    plugins: isPublic ? [react(), publicEntry] : [react()],
    build: isPublic ? { outDir: 'dist-public' } : {},
    // The backend only allows this origin (CORS_ORIGINS), so a dev server that quietly moved to 5174 would fail every
    // request. Exit with "port in use" instead, so a leftover dev server is obvious.
    server: {
      port: 5173,
      strictPort: true,
      proxy: isPublic ? { '/api': process.env.PUBLIC_API ?? 'http://127.0.0.1:8100' } : undefined,
    },
  }
})
