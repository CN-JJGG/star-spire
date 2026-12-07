import type { Frame } from "../protocol/frames";

/**
 * 底部状态条（`Status`，BridgeWindow.xaml:84）的文案 —— 取值全部照抄基线，不另造。
 *
 * 基线里 Status.Text 只在这几处赋值：
 *   BridgeWindow.xaml.cs:41  「请等待群岛生成战役完成。」
 *   BridgeWindow.xaml.cs:58  「正在连接本局群岛服务器…」
 *   BridgeWindow.xaml.cs:169 「群岛正在生成种子与服务器文件…」
 *   BridgeWindow.xaml.cs:92  运行中「关卡启动中或进行中」，否则 \"\"（清空）
 * 其余时刻（商店/背包/设施…）本来就不改状态条，所以这里返回 null = 不动。
 */
export type StatusPhase = "idle" | "connecting" | "generating" | "live";

export interface StatusState {
  phase: StatusPhase;
  /** route 帧的 running（战斗锁）。 */
  running: boolean;
  /** 最近一帧 launch 的 accepted；undefined = 还没收到。 */
  accepted?: boolean;
}

export const INITIAL_STATUS: StatusState = { phase: "idle", running: false };

export const STATUS_TEXT = {
  connecting: "正在连接本局群岛服务器…",
  generating: "群岛正在生成种子与服务器文件…",
  generatingWait: "请等待群岛生成战役完成。",
  running: "关卡启动中或进行中",
} as const;

/**
 * 状态条文案。返回 null 表示这一帧不动状态条。
 * running 的变化只在 route 帧里生效（:70 读 running，:92 写文案）。
 */
export function statusText(frame: Frame | null | undefined, state: StatusState): string | null {
  if (state.phase === "connecting") return STATUS_TEXT.connecting;
  if (state.phase === "generating") return STATUS_TEXT.generating;
  if (!frame) return null;
  switch (frame.event) {
    case "route": {
      // :92 —— 运行中锁战斗，状态条给出「关卡启动中或进行中」；否则清空。
      const running = (frame as { running?: boolean }).running === true;
      return running ? STATUS_TEXT.running : "";
    }
    case "launch":
      // :116 —— accepted=true 视为关卡已起（:92 那条同样受理）；不接受由 notice 说明，状态条不动。
      return (frame as { accepted?: boolean }).accepted === true ? STATUS_TEXT.running : null;
    default:
      return null;
  }
}

/** 战斗锁：只有 launch / route 帧能改（:72 deck.SetBattle(running)、:116 SetBattle(accepted)）。 */
export function nextBattleLock(frame: Frame, locked: boolean): boolean {
  if (frame.event === "route") return (frame as { running?: boolean }).running === true;
  if (frame.event === "launch") return (frame as { accepted?: boolean }).accepted === true;
  return locked;
}
