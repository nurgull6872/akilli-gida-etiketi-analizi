import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Geliştirmede API istekleri yerel FastAPI servisine gider (uvicorn gida.servis:app, 8000)
const API = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(
      ['/urun', '/ara', '/analiz', '/ocr', '/saglik'].map((yol) => [yol, API]),
    ),
  },
})
