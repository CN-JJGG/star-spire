import { useSyncExternalStore } from "react";
import type { Dict, Frame, FrameMap, FrameOf, WalletFrame } from "../protocol/frames";

type Wallet = Omit<WalletFrame, "event">;
const walletEvents = new Set(["wallet", "route", "shop", "facility", "mengsk_fiscal", "mengsk_policy"]);

/**
 * 帧 store：useSyncExternalStore 单一事实来源，不引状态库。
 *
 * 语义照 BridgeWindow.xaml.cs:66-116 的分发表 —— WPF 版是收到什么就立刻刷哪块面板；
 * 这里保存「每个 event 的最新一帧」，屏幕各自订阅自己那一份。
 * 新增在场帧会让快照对象换新，订阅者才会重渲染。
 */
export interface FrameState {
  /** 最新路由帧：没有它就没有星图（BridgeWindow.xaml.cs:92 切到 Route）。 */
  route: Frame | null;
  wallet: Wallet | null;
  /** 最近 650 条控制台输出（BridgeWindow.xaml.cs:99 AppendConsole）。 */
  console: string[];
  /** 累计收到的控制台输出条数，reset 时保留以便游标继续推进。 */
  consoleCount: number;
  /** 最近一条提示框内容（BridgeWindow.xaml.cs:111-113 ShowNotice）。 */
  notice: { message: string; seq: number } | null;
  /** 浮窗/场景类帧：按 event 归档的最近一帧。 */
  latest: FrameMap;
  /** 最近收到的那一帧（帧路由用）：latest 的键序是首次出现顺序，
   *  `Object.values(latest).at(-1)` 在 route→choices→route 之后会取到旧的 choices。 */
  last: Frame | null;
  /** 已收到的全部帧（调试用，屏幕别拿它做渲染依赖）。 */
  count: number;
  connected: boolean;
}

const initial: FrameState = { route: null, wallet: null, console: [], consoleCount: 0, notice: null, latest: {}, last: null, count: 0, connected: false };

let state: FrameState = initial;
const listeners = new Set<() => void>();

const emit = () => {
  for (const l of listeners) l();
};

export const frames = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): FrameState {
    return state;
  },
  reset() {
    state = { ...initial, consoleCount: state.consoleCount };
    emit();
  },
  setConnected(connected: boolean) {
    state = { ...state, connected };
    emit();
  },
  push(frame: Frame) {
    const latest = { ...state.latest, [frame.event]: frame };
    const consoleLines =
      frame.event === "console"
        // OptionsDialog.cs:160 —— 控制台上限 650 行（原来截 200，日志比原版短）
        ? [...state.console, String((frame as Dict).message ?? "")].slice(-650)
        : state.console;
    const notice =
      frame.event === "notice" ? { message: String((frame as Dict).message ?? ""), seq: frame.seq } : state.notice;
    const { credits, creditFloor } = frame as Partial<WalletFrame>;
    const wallet = walletEvents.has(frame.event) && typeof credits === "number" && typeof creditFloor === "number" &&
      (!state.wallet || frame.seq >= state.wallet.seq)
      ? { credits, creditFloor, seq: frame.seq }
      : state.wallet;
    state = {
      ...state,
      latest,
      console: consoleLines,
      consoleCount: state.consoleCount + (frame.event === "console" ? 1 : 0),
      notice,
      wallet,
      route: frame.event === "route" ? frame : state.route,
      last: frame,
      count: state.count + 1,
    };
    emit();
  },
};

/** 订阅读取：组件里直接 `useFrames()` 拿整份状态。 */
export function useFrames(): FrameState {
  return useSyncExternalStore(frames.subscribe, frames.getSnapshot, frames.getSnapshot);
}

const connectedSnapshot = () => frames.getSnapshot().connected;
export function useConnected() {
  return useSyncExternalStore(frames.subscribe, connectedSnapshot, connectedSnapshot);
}

const walletSnapshot = () => frames.getSnapshot().wallet;

export function useWallet(): Wallet | null {
  return useSyncExternalStore(frames.subscribe, walletSnapshot, walletSnapshot);
}

export function latestSupport(state: FrameState) {
  const route = latestOf(state, "route");
  const support = latestOf(state, "support");
  return support && (!route || support.seq > route.seq) ? support : route ?? null;
}

const supportSnapshot = () => latestSupport(frames.getSnapshot());

export function useSupport() {
  return useSyncExternalStore(frames.subscribe, supportSnapshot, supportSnapshot);
}

/** 只拿某一种帧的最新一份；没有返回 null。类型按 event 取（FrameOf），屏幕不再自己写断言。 */
export function useLatest<E extends string>(event: E): FrameOf<E> | null {
  const snapshot = () => latestOf(frames.getSnapshot(), event);
  return useSyncExternalStore(frames.subscribe, snapshot, snapshot);
}

/** 同上，但取的是调用方已经订阅到的那份快照里的帧（不必再订阅一次）。 */
export function latestOf<E extends string>(state: FrameState, event: E): FrameOf<E> | null {
  return (state.latest[event] as FrameOf<E> | undefined) ?? null;
}

export function latestMengskPage(state: FrameState) {
  const fiscal = latestOf(state, "mengsk_fiscal");
  const policy = latestOf(state, "mengsk_policy");
  if (policy && (!fiscal || policy.seq > fiscal.seq)) return { tab: "policy" as const, frame: policy };
  return fiscal ? { tab: "fiscal" as const, frame: fiscal } : null;
}

/** 只拿控制台行。 */
export function useConsole(): string[] {
  const snapshot = () => frames.getSnapshot().console;
  return useSyncExternalStore(frames.subscribe, snapshot, snapshot);
}
