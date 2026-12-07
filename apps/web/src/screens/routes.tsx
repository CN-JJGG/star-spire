import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";

/**
 * 屏幕表 —— 每一屏由负责它的代理实现，这里只登记名字与懒加载入口。
 * 新增/改名请改这张表，不要在各屏里互相 import（PORT-CONTRACT §5 屏幕归属）。
 */
export type ScreenName =
  | "home"
  | "setup"
  | "route"
  | "story"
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
      <Screen />
    </Suspense>
  );
}

export const screenNames = Object.keys(registry) as ScreenName[];
