import { useSyncExternalStore } from "react";
import type { RouteFrame, ShopFrame, ShellFrame, ChoicesFrame, EffectRow, EffectsFrame, SnapshotEvent, CommandHelp, LaunchFrame } from "../protocol/events";

export type ConnState = "idle" | "connecting" | "open" | "closed";

export interface SessionState {
  conn: ConnState;
  port: number | null;
  /** 全量快照：键 = 事件名。每次推送整体替换，不做增量合并。 */
  route: RouteFrame | null;
  shop: ShopFrame | null;
  inventory: ShopFrame | null;
  facility: ShellFrame | null;
  choices: ChoicesFrame | null;
  briefing: Record<string, unknown> | null;
  primal: Record<string, unknown> | null;
  eventDetail: Record<string, unknown> | null;
  developerShop: Record<string, unknown> | null;
  mengsk: Record<string, unknown> | null;
  /** effects 帧的行；null = 没有打开过（空数组表示打开了，但当前没有效果）。 */
  effects: EffectRow[] | null;
  notices: { id: number; message: string; at: number }[];
  consoleLines: string[];
  /** 后端 console 帧夹带的命令表（帮助弹窗打开时现取）；null = 还没收到。 */
  consoleCommands: CommandHelp[] | null;
  savePrompt: { name: string } | null;
  /** 启动遮罩：launch 帧 accepted 为真时挂上，下一次 route 快照（或重连的 ready）收起。 */
  launch: LaunchFrame | null;
  /** launch 帧到达次数（放行与拒绝都算）：简报的「开始任务」据此在收到回话后解除置灰。 */
  launchSeq: number;
  error: string | null;
}

const initial: SessionState = {
  conn: "idle", port: null, route: null, shop: null, inventory: null, facility: null,
  choices: null, briefing: null, primal: null, mengsk: null, eventDetail: null, developerShop: null,
  effects: null, notices: [], consoleLines: [], consoleCommands: null,
  savePrompt: null, launch: null, launchSeq: 0, error: null,
};

let state: SessionState = initial;
const listeners = new Set<() => void>();
let noticeSeq = 0;

/** 帧载荷在运行时由后端保证形状；类型在这里收口，避免每次 setState 都写 `as unknown as`。 */
const asFrame = <T,>(raw: Record<string, unknown>): T => raw as unknown as T;

function emitChange() {
  for (const l of listeners) l();
}

export function setState(patch: Partial<SessionState> | ((s: SessionState) => Partial<SessionState>)) {
  const next = typeof patch === "function" ? patch(state) : patch;
  state = { ...state, ...next };
  emitChange();
}

/** 处理一帧后端消息。未知事件只记日志，不抛错 —— 后端先行加事件时前端不会白屏。 */
export function applyFrame(raw: Record<string, unknown>) {
  const event = String(raw.event ?? "");
  switch (event) {
    case "route": setState({ route: asFrame<RouteFrame>(raw), launch: null }); return;
    case "shop": setState({ shop: asFrame<ShopFrame>(raw) }); return;
    case "inventory": setState({ inventory: asFrame<ShopFrame>(raw) }); return;
    case "facility": setState({ facility: asFrame<ShellFrame>(raw) }); return;
    case "choices": {
      // 待领取物资（collect）没有剩余项就是领完了：清空帧，别把旧选项留在面板上。
      const done = raw.command === "collect" && Array.isArray(raw.options) && raw.options.length === 0;
      setState({ choices: done ? null : asFrame<ChoicesFrame>(raw) });
      return;
    }
    case "briefing": setState({ briefing: raw }); return;
    case "primal": case "primal_error": setState({ primal: raw }); return;
    case "mengsk_fiscal": case "mengsk_policy": setState({ mengsk: raw }); return;
    case "event_detail": setState({ eventDetail: raw }); return;
    case "developer_shop": setState({ developerShop: raw }); return;
    case "effects": {
      const frame = asFrame<EffectsFrame>(raw);
      setState({ effects: Array.isArray(frame.rows) ? frame.rows : [] });
      return;
    }
    case "notice": setState((s) => ({ notices: [...s.notices, { id: ++noticeSeq, message: String(raw.message ?? ""), at: Date.now() }] })); return;
    case "console": {
      // 带 message 的是日志行；带 commands 的是帮助弹窗现取的命令表（后端 actions/console.py）。
      const commands = Array.isArray(raw.commands) ? (raw.commands as CommandHelp[]) : null;
      setState((s) => ({
        consoleCommands: commands ?? s.consoleCommands,
        consoleLines: "message" in raw ? [...s.consoleLines.slice(-400), String(raw.message ?? "")] : s.consoleLines,
      }));
      return;
    }
    case "save_prompt": setState({ savePrompt: { name: String(raw.name ?? "") } }); return;
    case "launch": {
      // 启动遮罩（Kivy 的 manager.launching，slay_command_ui.py:1501-1516）：accepted 才算在启动。
      // 关卡名借道正要收起的简报帧；launch 帧本身只有 accepted（见 protocol/events.ts 的 TODO(protocol)）。
      const title = (state.briefing as { title?: string } | null)?.title ?? null;
      // 被拒时简报留在原地（Kivy slay_mission_briefing.py:342-350 等 launch 回调才 dismiss），
      // 失败原因由后端随帧发的 notice 给（actions/battle.py）。
      if (raw.accepted !== true) {
        setState((s) => ({ launch: null, launchSeq: s.launchSeq + 1 }));
        return;
      }
      setState((s) => ({ launch: { accepted: true, title }, choices: null, briefing: null, launchSeq: s.launchSeq + 1 }));
      return;
    }
    case "error": setState({ error: String(raw.message ?? ""), conn: "closed", launch: null }); return;
    case "ready": setState({ port: Number(raw.port ?? 0), error: null, launch: null }); return;
    default: console.debug("[slay] unhandled event", event, raw);
  }
}

/** 前端本地提示（后端没有对应事件时用）。 */
export function notify(message: string) {
  setState((s) => ({ notices: [...s.notices, { id: ++noticeSeq, message, at: Date.now() }] }));
}

export function closePanel(event: SnapshotEvent | "choices" | "briefing" | "effects") {
  setState({ [event]: null } as Partial<SessionState>);
}

export function useSession(): SessionState {
  return useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    () => state,
  );
}
