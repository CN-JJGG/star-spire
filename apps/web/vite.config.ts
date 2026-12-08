import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/**
 * Monohud（https://github.com/jshguo-labs/monohud，MIT）**没有发布到 npm**
 * （`@monohud/*` 在 registry 上都是 404），所以按源码接：
 * 源码在 vendor/monohud，各包的 `main` 指向未提交的 dist/，这里直接指到 src/，
 * 由 Vite 编译 TS/TSX —— 不引入它自己的 tsdown 构建链。
 * 它要求 @base-ui/react（已装）、react 18/19（本项目 18）。
 */
const monohud = (pkg: string) =>
  fileURLToPath(new URL(`../../vendor/monohud/packages/${pkg}/src/`, import.meta.url));

// 开发时 /api 走本机 Python 服务；VITE_FIXTURES=1 时前端根本不发请求（见 src/session/connect.ts）。
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5183,
    proxy: { "/api": { target: "http://127.0.0.1:8770", changeOrigin: true } },
  },
  // 前端产物必须避开 /assets —— 那个前缀是 PORT-CONTRACT §2 留给游戏图集（slay_assets）的，
  // 撞上就是 index.html 引用的 JS 404、整页白屏。产物走 /static/*。
  build: { outDir: "dist", emptyOutDir: true, assetsDir: "static" },
  resolve: {
    // vendor/ 下的 monohud 源码不在 node_modules 里，Node 解析走不到 react；
    // dedupe 强制这些包从本应用的 node_modules 解析（也避免双份 React）。
    dedupe: ["react", "react-dom", "@base-ui/react"],
    alias: [
      // 顺序有意义：更具体的先匹配
      { find: /^@monohud\/hologram\/react$/, replacement: monohud("hologram") + "react.tsx" },
      { find: /^@monohud\/hologram$/, replacement: monohud("hologram") + "index.ts" },
      { find: /^@monohud\/react$/, replacement: monohud("react") + "index.ts" },
      { find: /^@monohud\/fx$/, replacement: monohud("fx") + "index.ts" },
      { find: /^@monohud\/tokens\/tokens.css$/, replacement: monohud("css") + "tokens.generated.css" },
      { find: /^@monohud\/tokens$/, replacement: monohud("tokens") + "index.ts" },
      { find: /^@monohud\/css$/, replacement: monohud("css") + "index.css" },
    ],
  },
});
