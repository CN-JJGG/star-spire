/**
 * RouteHud.cs —— 54px 顶栏 + 51px RaceDock。
 *
 * 顶栏在 XAML 里是 Route 这个 DockPanel 的第一个子元素（BridgeWindow.xaml:54-87，Height 54），
 * 而市场 / 军备库 / 设施这些面板是它的兄弟、RowSpan=2 + Margin 0,54,0,0 让出这 54px
 * （BridgeWindow.xaml:316 起）。所以这里只导出两块，不再自带页面外壳：
 *   <Hud/>       —— 54 顶栏，任何「有旅程在跑」的屏幕都能复用；
 *   <RaceDock/>  —— 底部六个导航钮（RouteHud.cs:14-22 + BridgeWindow.xaml:466-470）。
 *
 * 顶栏的实现体在 ui/topbar（基座 + 六套指挥官皮肤）；这里只转发，导出名与签名都不变。
 */

import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import type { RouteFrame } from "../../protocol/frames";

/** 星图、事件与常驻顶栏共用这一帧，切页不重新请求存档列表。 */
export function journeyTitle(frame: RouteFrame, run: string): string {
  const name = frame.journeyName?.trim();
  if (name) return name;
  if (isFixturesEnabled()) return FIXTURE_JOURNEYS.items.find((item) => item.id === run)?.name || run || "当前旅程";
  return run || "当前旅程";
}

export { Hud, sectorLine, type HudProps } from "../../ui/topbar";

/* ───────────── RaceDock（RouteHud.cs:14-22 DockSelection + xaml:466-470） ─────────────
   实现搬到了 shell/dock.tsx（六屏共用的全局外框）；这里只转发，导出名与签名都不变。 */
export { RaceDock, facilityTitle, type RaceDockProps, type DockScreen } from "../../shell/dock";
