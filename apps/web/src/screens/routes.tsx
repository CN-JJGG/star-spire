import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { usePreviewRouteOverride } from "../dev/commanderPreview";
import "../styles/commander.css";

/** 出图用：地址带 ?commander= 时把 route 帧也换成该指挥官，底栏与顶栏才和被预览的页一致。 */
function PreviewRouteOverride() {
  usePreviewRouteOverride();
  return null;
}

/**
 * 屏幕表 —— 每一屏由负责它的代理实现，这里只登记名字与懒加载入口。
 * 新增或改名只改这张表，屏幕之间不互相 import（PORT-CONTRACT §5 屏幕归属）。
 */
export type ScreenName =
  | "home"
  | "setup"
  | "route"
  | "story"
  | "victory"
  | "shop"
  | "inventory"
  | "facility"
  | "mengsk"
  | "primal"
  | "saves"
  | "settings"
  | "console";

const registry: Record<ScreenName, LazyExoticComponent<ComponentType>> = {
  home: lazy(() => import("./home")),
  setup: lazy(() => import("./setup")),
  route: lazy(() => import("./route")),
  story: lazy(() => import("./story")),
  victory: lazy(() => import("./victory")),
  shop: lazy(() => import("./shop")),
  inventory: lazy(() => import("./inventory")),
  facility: lazy(() => import("./facility")),
  mengsk: lazy(() => import("./mengsk")),
  primal: lazy(() => import("./primal")),
  saves: lazy(() => import("./saves")),
  settings: lazy(() => import("./settings")),
  console: lazy(() => import("./console")),
};

export function renderScreen(name: ScreenName) {
  const Screen = registry[name];
  return (
    <Suspense fallback={null}>
      {/* 换屏动效：整屏淡入上移 + 顶上一道主题色扫光（styles/commander.css 的 .ss-screen-enter）。
          路由换屏时这一层重挂，动画随之重播；系统「减少动态效果」或设置关掉动画时立即到达。 */}
      <div className="ss-screen-enter" data-screen-frame={name}>
        <PreviewRouteOverride />
        <Screen />
      </div>
    </Suspense>
  );
}

export const screenNames = Object.keys(registry) as ScreenName[];
