import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { biotronFavicon } from '@biotron/style/vite';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), biotronFavicon()],
  envDir: false,
  server: {
    // Bind all interfaces for explicit forwarding when needed.
    host: true,
    port: 5174,
    strictPort: true,
  },
  preview: { host: true, port: 5174, strictPort: true },
});
