import { createReadStream, existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, type Plugin } from "vite";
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

/**
 * 开发期把 /Runtime 指到仓库的 runtime/Runtime（3D 预览的 manifest 与模型都在这儿）。
 * 生产由 server/slay_web 的 /Runtime 路由提供；Vite 默认没有这条路由，会把 404 兜底成 index.html，
 * 页面 fetch 到 HTML 后 JSON.parse 失败 → 收不到 ready → 3D 预览被判为缺口。
 */
const RUNTIME_ROOT = fileURLToPath(new URL("../../runtime/Runtime/", import.meta.url));
const MIME: Record<string, string> = {
  ".json": "application/json; charset=utf-8",
  ".glb": "model/gltf-binary",
  ".gltf": "model/gltf+json",
  ".bin": "application/octet-stream",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".js": "text/javascript; charset=utf-8",
};
const serveRuntime = (): Plugin => ({
  name: "serve-runtime-runtime",
  configureServer(server) {
    server.middlewares.use("/Runtime", (req, res, next) => {
      const rel = decodeURIComponent((req.url ?? "/").split("?")[0]);
      const file = path.resolve(RUNTIME_ROOT, "." + rel);
      if (!file.startsWith(RUNTIME_ROOT)) return next();
      try {
        if (!statSync(file).isFile()) return next();
      } catch {
        return next();
      }
      res.setHeader("Content-Type", MIME[path.extname(file).toLowerCase()] ?? "application/octet-stream");
      createReadStream(file).pipe(res);
    });
  },
});

// 开发时 /api 走本机 Python 服务；VITE_FIXTURES=1 时前端根本不发请求（见 src/session/connect.ts）。
// The compact stage and the roster share the same framed, ready-to-render models.
const stageRoot = fileURLToPath(new URL("./public/commander-stage/v1/Commanders/", import.meta.url));
const framed = JSON.parse(readFileSync(path.join(stageRoot,"framing.json"),"utf8")).actors;
const stageIds = Object.keys(framed).filter(id => /^[a-z0-9_-]+$/.test(id) && [
  id+".json", id+".skin.gz", id+".materials.json", "portraits/"+id+"-avatar.webp",
  "portraits/"+id+"-bust.webp", "portraits/"+id+"-full.webp",
  ...(id === "dehaka" ? [] : ["bake/model-ao-"+id+".bin"]),
].every(file => existsSync(path.join(stageRoot,file))));

export default defineConfig({
  define: { "import.meta.env.SPIRE_STAGE_IDS": JSON.stringify(stageIds) },
  plugins: [react(), tailwindcss(), serveRuntime()],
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
