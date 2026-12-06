import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  base: './',
  plugins: [react()],
  resolve: {
    alias: {
      '@': decodeURIComponent(new URL('./src', import.meta.url).pathname),
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: 'inline',
    minify: false,
    target: 'es2020',
  },
});
