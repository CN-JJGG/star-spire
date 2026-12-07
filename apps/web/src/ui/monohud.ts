/**
 * Monohud 接入层（https://github.com/jshguo-labs/monohud，MIT）。
 *
 * 它**没有发布到 npm**，源码在 `vendor/monohud`，Vite/tsconfig 的别名直接指到 `src/`
 * （见 vite.config.ts 的 `monohud()`）。样式在同一条链上：`@monohud/css` → src/index.css。
 *
 * 用法（后续美化时）：
 *   <MonohudProvider motion="full" theme="ion">…</MonohudProvider>
 * 注意：它自带一层世界观（Cockpit/Starfield/Hologram），与星际尖塔的原版皮肤是两套视觉语言；
 * 现在只把它按需挂在独立区域，**不要**直接替换 ui/ 里的贴皮控件。
 */
import "@monohud/css";

export { Button, Panel } from "@monohud/react";
export { MonohudProvider } from "@monohud/react";
export { Meter, Progress } from "@monohud/react";
export type { MonohudProviderProps, Theme } from "@monohud/react";
