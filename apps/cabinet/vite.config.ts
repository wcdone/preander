import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: '/cabinet/',
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // Проксирование REST кабинета на API в dev-режиме (см. TODO §12.5)
      '/api': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
    },
  },
});
