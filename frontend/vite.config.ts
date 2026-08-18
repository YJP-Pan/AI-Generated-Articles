import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  // 用 loadEnv 而非 process.env，就不需要 @types/node
  const env = loadEnv(mode, ".", "VITE_");

  // vite 預設只放行 IP 與 localhost 當 Host，其餘一律回 403（DNS rebinding 防護）。
  // 內網同事用 http://主機名稱.local:5173 連就會被擋，所以把 .local 加進白名單。
  // 需要其他網域名稱時用 VITE_ALLOWED_HOSTS 逗號分隔補上。
  const allowedHosts = [
    ".local",
    ...(env.VITE_ALLOWED_HOSTS ?? "").split(",").map((h) => h.trim()).filter(Boolean),
  ];

  // 前後端分離：前端只認 /api，實際位址由 proxy 決定，不寫死在程式碼裡
  const proxy = {
    "/api": {
      target: env.VITE_API_TARGET ?? "http://127.0.0.1:8000",
      changeOrigin: true,
    },
  };

  return {
    plugins: [react()],
    // host: true 才會綁 0.0.0.0，內網其他機器連得進來
    server: { host: true, port: 5173, proxy, allowedHosts },
    // preview 是用來檢查 production build 的，沒有 proxy 的話整個 app 都連不上 API
    preview: { host: true, port: 4173, proxy, allowedHosts },
  };
});
