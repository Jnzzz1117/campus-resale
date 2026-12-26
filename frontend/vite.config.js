import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  base: "/static/spa/",
  build: { outDir: "../static/spa", emptyOutDir: true },
  server: {
    proxy: Object.fromEntries(["/api", "/media", "/accounts", "/demo", "/sell", "/static/market"].map(path =>
      [path, "http://127.0.0.1:8096"])),
  },
});
