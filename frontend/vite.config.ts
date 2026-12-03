import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// The backend's CORS allows only :5173, so fail loudly instead of drifting to another port.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
});
