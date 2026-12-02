import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { biotronFavicon } from '@biotron/style/vite';
import { fileURLToPath, URL } from 'node:url';
import { seoPages } from './seo-plugin.ts';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), biotronFavicon(), seoPages()],
  envDir: false,
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  // Dev, built preview, and Compose share the app's canonical local port.
  // Run one mode at a time; a conflict must not silently change the URL.
  server: { host: true, port: 5173, strictPort: true },
  preview: { host: true, port: 5173, strictPort: true },
  build: {
    target: 'es2020',
    rolldownOptions: {
      output: {
        // Vite 8 bundles with Rolldown, which dropped the object form of
        // `manualChunks`. The same three chunks come back as ordered groups.
        // `three` is declared first so the renderer keeps its own chunk instead
        // of being pulled into the wrappers that import it.
        codeSplitting: {
          groups: [
            { name: 'three', test: /node_modules[\\/]three[\\/]/ },
            {
              name: 'r3f',
              test: /node_modules[\\/](@react-three|three-stdlib|postprocessing)[\\/]/,
            },
            { name: 'gsap', test: /node_modules[\\/](gsap|@gsap)[\\/]/ },
          ],
        },
      },
    },
  },
});
