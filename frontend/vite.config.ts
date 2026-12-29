import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs on 127.0.0.1:8765 (KEYWEFT_API_PORT overrides it, which the
// end-to-end tests use). The dev server proxies /api so the browser sees a
// single origin, the same as the production single-port mode.
const api = `http://127.0.0.1:${process.env.KEYWEFT_API_PORT || '8765'}`

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: { '/api': { target: api, changeOrigin: false } },
  },
  preview: { host: '127.0.0.1', port: 4173, proxy: { '/api': { target: api } } },
})
