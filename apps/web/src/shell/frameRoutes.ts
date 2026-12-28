import type { ChoicesFrame, Frame } from "../protocol/frames";
import { isCards, type PanelName } from "./panels";

/**
 * 帧路由 —— 把 session.py 推来的帧翻译成「现在该显示哪一屏」。
 *
 * 行为照 `BridgeWindow.xaml.cs` EnterCampaign 的 `switch(msg.event)`（55-120 行）+ 各 Show*()。
 * 纯函数：不碰 store、不碰 DOM；面板全量在 panels.ts，这里只报「主屏 + 叠层」。
 *
 * 浮窗类（save_prompt / event_detail / effects / console / primal / primal_error /
 * developer_shop）在基线里是独立 ToolWindow（OverlayPanel 栈），不动主视图，overlay 返回 null。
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
  | "console";

/** 主视图里能由帧直接打开的叠层（panel / 浮窗名）。 */
export type OverlayName = Exclude<PanelName, "main"> | "primal" | "effects" | "event_detail" | "save_prompt";

export interface ViewState {
  screen: ScreenName;
  overlay?: OverlayName | null;
}

export interface RouteResult {
  screen: ScreenName;
  overlay: OverlayName | null;
  /** 「查看航线」按钮（xaml: EffectsAction）—— ShowEncounter 显示、route 帧隐藏、choices 列表不碰。 */
  effectsVisible: boolean;
}

/** 未知帧（含 HTTP 层 `event:"closed"`）不改变任何东西。 */
export function routeFrame(frame: Frame, state: ViewState): RouteResult {
  const stay: RouteResult = { screen: state.screen, overlay: state.overlay ?? null, effectsVisible: false };
  switch (frame.event) {
    case "route":
      // :69 / :92 —— 关 facility/market/bag/briefing/room 并切到 route 屏。
      return { screen: "route", overlay: null, effectsVisible: false };
    case "choices": {
      const choice = frame as ChoicesFrame;
      // :135-136 —— 带 scene 的 choices 是事件场景，叠在星图内容格里。
      if (choice.scene) return { screen: "story", overlay: "story", effectsVisible: true };
      // :137-154 —— 奖励卡与列表都进 Room 面板；Route 收起。
      return { screen: "story", overlay: "room", effectsVisible: false };
    }
    case "launch_status":
    case "launch":
      // :116 —— 只把战斗锁成 accepted；accepted=false 额外弹提示，不切屏。
      return stay;
    case "victory":
      // 终局胜利结算（一周目通关）：切到通关结算画面。
      return { screen: "victory", overlay: null, effectsVisible: false };
    case "briefing":
      // Briefing.cs:40 —— BriefingPanel 盖住全局（xaml:135 RowSpan=3），是**跨屏覆盖层**：
      // 星图上点关卡（preview）或「开始任务」都会来这一帧，所以必须切到承载它的屏，
      // 否则 overlay 记了却没人渲染（星图点关卡不弹简报就是这个原因）。
      return { screen: "story", overlay: "briefing", effectsVisible: false };
    case "shop":
      return { ...stay, overlay: "market" };
    case "inventory":
      // Bag.cs:21 —— 军备库在 BagPanel，仍是主视图那套（不是 mengsk）。
      return { ...stay, overlay: "bag" };
    case "facility":
      return { ...stay, overlay: "facility" };
    case "mengsk_fiscal":
    case "mengsk_policy":
      // MengskStatecraft.cs:41 —— 两者都铺在 FacilityPanel 上，页内区分。
      return { ...stay, overlay: "facility" };
    case "primal":
    case "primal_error":
      // :100-101 —— 进化腔是独立窗口（PrimalChamber），主视图不动。
      return { ...stay, overlay: "primal" };
    case "event_detail":
      return { ...stay, overlay: "event_detail" };
    case "effects":
      // RouteHud.cs:36 —— ToolWindow("事件效果")。
      return { ...stay, overlay: "effects" };
    case "save_prompt":
      // SaveBrowser.cs:29 —— ManualSaveDialog 是 ToolWindow。
      return { ...stay, overlay: "save_prompt" };
    case "console":
      // :99 —— 只往控制台追加行，不动主视图也不弹浮窗。
      return stay;
    default:
      // notice / error：提示框另走 NoticeBridge；不切屏。
      return stay;
  }
}

export { isCards };
