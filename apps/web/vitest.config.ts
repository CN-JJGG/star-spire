import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config";

// 复用 vite.config.ts 的 monohud 别名（@monohud/* 是 vendor 里的源码，不是 npm 包）
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: { environment: "jsdom", include: ["src/**/*.test.ts", "src/**/*.test.tsx"] },
  }),
);
