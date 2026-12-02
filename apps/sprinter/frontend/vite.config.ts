import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';
import { biotronFavicon } from '@biotron/style/vite';

export default defineConfig({
  plugins: [react(), tailwindcss(), biotronFavicon()],
  envDir: false,
  server: { host: true, port: 5175, strictPort: true },
  preview: { host: true, port: 5175, strictPort: true },
});
