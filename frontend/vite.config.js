import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  server: {
    proxy: {
      "/api": mode === "demo" ? {
        target: "https://feediq-cs351.vercel.app",
        changeOrigin: true
      } : {
        target: process.env.FEEDIQ_API_ORIGIN || "http://127.0.0.1:8000",
        rewrite: path => path.slice(4)
      }
    }
  }
}));
