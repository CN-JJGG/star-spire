import { defineConfig, mergeConfig } from "vite";
import base from "./vite.config";

/**
 * 出图用的 dev server 配置：只比 vite.config.ts 多一条 —— 忽略编辑器原子写盘留下的临时目录。
 *
 * 并行改文件时，写盘工具会先建 `<名字>.<pid>.<uuid>.tmpdir` 目录再改名；
 * Vite 的文件监听去 watch 这种目录会抛 EBUSY，整个 dev server 直接退出（Node 24 + Windows）。
 * 忽略掉它们，dev server 就不会因为别人正在写文件而崩。
 *
 *   npx vite --config vite.preview.config.ts --port 5183 --strictPort
 */
export default mergeConfig(
  base,
  defineConfig({
    server: {
      watch: {
        ignored: [/\.tmpdir($|\/)/, /\.tmp$/, /(^|[\\/])\.git([\\/]|$)/, /node_modules/],
      },
    },
  }),
);
