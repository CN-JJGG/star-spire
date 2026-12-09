/**
 * Monohud 接入层（https://github.com/jshguo-labs/monohud，MIT）。
 *
 * 它**没有发布到 npm**，源码在 `vendor/monohud`，Vite/tsconfig 的别名直接指到 `src/`
 * （见 vite.config.ts 的 `monohud()`）。样式在同一条链上：`@monohud/css` → src/index.css。
 *
 * 业务代码只用 `src/ui/hud.tsx` 里包好的控件（皮肤、主题色、尺寸都在那边）；
 * 这里只负责把需要的原语转发出来。
 */
import "@monohud/css";

export { Button, Checkbox, DataList, Frame, Hatch, Hologram, Input, Meter, Panel, Progress, Reticle, Select, Slider, Switch, TacticalVolume, Tag, Tooltip } from "@monohud/react";
export { MonohudProvider } from "@monohud/react";
export type { ButtonProps, MonohudProviderProps, Theme } from "@monohud/react";
