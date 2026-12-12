import { defineConfig } from "vite";

export default defineConfig({
  server: {
    proxy: {
      "/api": {
        target: process.env.FEEDIQ_API_ORIGIN || "http://127.0.0.1:8000",
        rewrite: path => path.slice(4)
      }
    }
  }
});
