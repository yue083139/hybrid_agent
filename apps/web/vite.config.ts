/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// gateway 預設綁 127.0.0.1:8000（risk-gate-mvp D11）
const GATEWAY = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      // changeOrigin 必須為 true：否則 Host 是 Vite 位址，被 gateway 的 Host 白名單擋成 403（risk-gate-mvp D11）
      "/v1": { target: GATEWAY, changeOrigin: true },
      "/healthz": { target: GATEWAY, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
  },
});
