import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// 构建目标对齐 WebView2（Chromium 110+），与启动器前端同一套 CI 步骤。
// 开发时把 /ws、/assets、/fonts、/stage 反代到本机 Python 后端（默认 8770）。
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "SLAY_");
  const BACKEND = env.SLAY_WEB_BACKEND ?? "http://127.0.0.1:8770";
  return {
    plugins: [react()],
    server: {
      port: 5184,
      strictPort: true,
      proxy: {
        "/ws": { target: BACKEND.replace("http", "ws"), ws: true },
        "/assets": BACKEND,
        "/fonts": BACKEND,
        "/stage": BACKEND,
        // 进化腔 3D：scene.js 从 /model-preview 取清单与 GLB（打包后由 aiohttp 提供）
        "/model-preview": BACKEND,
        // 主菜单/星图 BGM（Theme/Music 只读静态）
        "/theme": BACKEND,
        "/commanders": BACKEND,
        // 启动器级 HTTP 端点（不属于游戏会话协议）：旅程列表与安装目录
        "/journeys": BACKEND,
        "/config": BACKEND,
      },
    },
    // 资源目录必须避开 /assets —— 那个前缀留给后端托管的 SC2 图标（slay_assets）。
    build: { outDir: "dist", assetsDir: "static", target: "chrome110", sourcemap: false, emptyOutDir: true },
  };
});
