import type { RouteFrame } from "../protocol/frames";
import { RaceDock } from "../screens/route/Hud";
import type { ScreenName } from "./frameRoutes";

/**
 * RaceDock（xaml:466-470，51px）—— 底部六个导航钮，**凡是 Route 可见的屏都在**。
 *
 * xaml:466 的 Visibility 绑定 `Route.Visibility`，而 Market / BagPanel / FacilityPanel 是
 * Route 的兄弟面板（RowSpan=2 + Margin 0,54,0,0），Route 一直在下面 —— 所以在基线里，
 * 商店 / 军备库 / 设施 / 帝国财政都看得见这条导航，「星图」钮就是回星图的入口
 * （RouteHud.cs:19-22：点星图先发 refresh 再换屏）。
 *
 * 星图屏自带 <RaceDock/>；这条路由壳只给「从星图跳过去的那些屏」补上同一条，
 * 免得玩家进了商店就出不来。
 */
export type DockActive = "map" | "shop" | "inventory" | "facility" | "fiscal";

const ACTIVE: Partial<Record<ScreenName, DockActive>> = {
  route: "map",
  story: "map", // 事件场景在星图内容格里（Encounter.cs:134 把 Route 一并点亮）
  shop: "shop",
  inventory: "inventory",
  facility: "facility",
  mengsk: "fiscal",
};

/** 这一屏该点亮哪个导航钮；null = 这屏没有 RaceDock（主菜单 / 选角 / 独立窗口）。 */
export function dockActive(screen: ScreenName): DockActive | null {
  return ACTIVE[screen] ?? null;
}

export interface JourneyDockProps {
  frame: RouteFrame | null;
  screen: ScreenName;
  onNavigate: (screen: string) => void;
}

/** 星图屏以外、由路由壳补挂的 RaceDock；没有 route 帧就没有旅程，不渲染。 */
export function JourneyDock({ frame, screen, onNavigate }: JourneyDockProps) {
  const active = dockActive(screen);
  if (!frame || active === null) return null;
  return <RaceDock frame={frame} active={active} onNavigate={onNavigate} />;
}
