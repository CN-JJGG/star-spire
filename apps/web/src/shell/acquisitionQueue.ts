import type { AcquiredEntry, AcquiredFrame } from "../protocol/frames";

/**
 * 获取提示队列 —— 独立于 overlay 浮窗栈的一套 FIFO 排队（宿主见 shell/AcquisitionBridge.tsx）。
 *
 * 形状照 ui/overlay.tsx 的模块级 state：subscribe / getSnapshot 直接喂 useSyncExternalStore，
 * 不引状态库。队列里只放**批次**（batch / seq / items / source）：一次获取一帧 = 一批 = 一窗，
 * 同批的所有条目在同一次窗口里列完，多批按到达顺序一窗一窗地过。
 *
 * 去重按 batch：后端重发同一批（重连、回放、重复 emit）不会弹第二次。
 * frames.reset()（刷新 / 重连 / 会话重开）时调用 reset()，队列与去重表一起清空。
 */
export interface AcquisitionBatch {
  /** 后端给的批次唯一键（去重依据）。 */
  batch: string;
  /** 那一帧的 seq：只用于调试与测试，不参与去重。 */
  seq: number;
  items: readonly AcquiredEntry[];
  /** 这一批的总体来源；条目自己的 source 优先。 */
  source?: string;
}

interface AcquisitionState {
  /** 待展示的批次，FIFO：queue[0] 是当前这一窗，confirm() 出队。 */
  queue: readonly AcquisitionBatch[];
}

let state: AcquisitionState = { queue: [] };
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

/** 已经收过的批次键。 */
const seen = new Set<string>();

export const acquisitionQueue = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): AcquisitionState {
    return state;
  },

  /** 收一帧 acquired：同 batch 只收一次；没有条目的批次不占一窗。返回是否真的入队。 */
  enqueue(frame: AcquiredFrame): boolean {
    if (seen.has(frame.batch)) return false;
    seen.add(frame.batch);
    // 空批次（后端没凑出任何条目）不值得弹一扇「本次没有获得新的物品」，直接跳过。
    if (frame.items.length === 0) return false;
    const batch: AcquisitionBatch = { batch: frame.batch, seq: frame.seq, items: frame.items, source: frame.source };
    state = { queue: [...state.queue, batch] };
    emit();
    return true;
  },

  /** 确认 / Esc：队首出队，下一批接着显示。 */
  confirm() {
    if (state.queue.length === 0) return;
    state = { queue: state.queue.slice(1) };
    emit();
  },

  /** frames.reset()：会话重开时清空队列与去重表，旧帧不再重放。 */
  reset() {
    seen.clear();
    if (state.queue.length === 0) return;
    state = { queue: [] };
    emit();
  },
};
