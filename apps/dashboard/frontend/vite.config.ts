import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: 5174,
    proxy: {
      "/api": {
        target: "http://localhost:8004",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      output: {
        // Caddy already routes dashboard assets with the index- prefix.
        chunkFileNames: "assets/index-[name]-[hash].js",
        assetFileNames: (asset) =>
          asset.name?.endsWith(".css") ? "assets/index-[name]-[hash][extname]" : "assets/[name]-[hash][extname]",
      },
    },
  },
});
