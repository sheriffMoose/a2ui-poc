/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';
import { materialSymbols } from './src/catalog/vite-plugin.ts';

// 5173 is taken on the study machine; fail loudly instead of drifting to another port.
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    materialSymbols({
      extra: ['gavel', 'shield_person', 'expand_more', 'contrast', 'light_mode', 'dark_mode'],
    }),
  ],
  server: { port: 5180, strictPort: true },
  preview: { port: 5180, strictPort: true, host: true },
  test: { environment: 'jsdom', include: ['src/**/*.test.tsx'], setupFiles: ['src/test-setup.ts'] },
});
