import type { ChoicesFrame, Frame } from "../protocol/frames";

/**
 * 面板显隐状态机 —— `MainViews` 的兄弟面板。
 *
 * XAML（BridgeWindow.xaml）：
 *   Route        52 行，RowSpan=2，标签栏占第一行
 *   Market      171 行，RowSpan=2，Margin 0,54,0,0   —— 让出 54 顶栏
 *   FacilityPanel 231 行，同上
 *   BagPanel    262 行，同上
 *   Room        125 行，Row=1（只在标签栏之下）
 * Shell 里只记「谁可见」；54 的让位由布局常量表达，不在这里算像素。
 */
export type PanelName = "main" | "market" | "facility" | "bag" | "briefing" | "room" | "story";

export type Panels = Record<PanelName, boolean>;

/** RouteHud 标签栏高度（BridgeWindow.xaml:84 Status 所在行）；面板 Margin 顶部让出它。 */
export const TOOLBAR_HEIGHT = 54;

export const PANELS: readonly PanelName[] = ["main", "market", "facility", "bag", "briefing", "room", "story"];

const only = (name: PanelName): Panels =>
  Object.fromEntries(PANELS.map((p) => [p, p === name])) as Panels;

export const INITIAL_PANELS: Panels = only("main");

/** 面板的既定盒子：铺满主视图 / 让出 54 顶栏 / 只在标签栏之下（Room，xaml:125 Grid.Row=1）。 */
export function panelBox(name: PanelName): { top: number; bottom: number } {
  switch (name) {
    case "market":
    case "facility":
    case "bag":
      return { top: TOOLBAR_HEIGHT, bottom: 0 };
    case "room":
      return { top: TOOLBAR_HEIGHT, bottom: 0 };
    default:
      return { top: 0, bottom: 0 };
  }
}

/** 任一给定帧里各面板「想不想显示」—— 照每个 Show*() 关兄弟面板的写法。 */
export function applyPanels(panels: Panels, frame: Frame): Panels {
  switch (frame.event) {
    case "route":
      // BridgeWindow.xaml.cs:69
      return only("main");
    case "choices": {
      const choice = frame as ChoicesFrame;
      // :136 ShowEncounter 把 Route 与 Encounter 一起点亮，场景叠在星图内容格里。
      if (choice.scene) return { ...only("main"), story: true };
      // :143 / :151 列表与奖励卡都收起 Route，只留 Room（Room 自己 Grid.Row=1）。
      return { ...only("main"), main: false, room: true };
    }
    case "briefing":
      // Briefing.cs:40 —— 叠在主视图上（xaml:135 RowSpan=3），其余不动。
      return { ...panels, briefing: true };
    case "shop":
      // Market.cs:240 —— 关 Facility/Bag，开 Market。
      return { ...panels, facility: false, bag: false, market: true };
    case "inventory":
      // Bag.cs:26 —— 关 Facility/Market，开 BagPanel。
      return { ...panels, facility: false, market: false, bag: true };
    case "facility":
      // Facility.cs:176 —— 关 Bag/Market，开 FacilityPanel。
      return { ...panels, bag: false, market: false, facility: true };
    case "mengsk_fiscal":
    case "mengsk_policy":
      // MengskStatecraft.cs:40 —— 关 Bag/Market/Primal，复用 FacilityPanel。
      return { ...panels, bag: false, market: false, facility: true };
    default:
      return panels;
  }
}

/** BridgeWindow.xaml.cs:121 —— 会话结束（finally）关掉全部兄弟面板，回到主视图。 */
export function closePanels(): Panels {
  return only("main");
}

/** 某面板当前是否可见（等价 WPF 的 `Visibility == Visible`）。 */
export function visible(panels: Panels, name: PanelName): boolean {
  return panels[name];
}

/** 奖励卡判定：`layout == "cards"`（BridgeWindow.xaml.cs:140；rewards.py:63/110、supply_cache.py:21）。 */
export function isCards(frame: ChoicesFrame): boolean {
  return frame.layout === "cards";
}
