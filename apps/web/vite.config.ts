/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// 只允許本機數字埠；make dev 的代理與 gateway 必須使用同一設定。
const gatewayPort = Number(process.env.HYBRID_DEV_GATEWAY_PORT ?? "8000");
if (!Number.isInteger(gatewayPort) || gatewayPort < 1024 || gatewayPort > 65535 || gatewayPort === 5173) {
  throw new Error("本機 gateway 埠設定無效");
}
const GATEWAY = `http://127.0.0.1:${gatewayPort}`;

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
      "/readyz": { target: GATEWAY, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
    // themeContrast.test.ts 以 ?raw 讀 App.css 計算對比；預設不處理 CSS 時 ?raw 讀回空字串。
    css: { include: [/App\.css/] },
  },
});
