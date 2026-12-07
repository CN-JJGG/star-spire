import { useSyncExternalStore } from "react";

/**
 * 迁移缺口登记处。
 *
 * 原则：**不静默降级**。缺图、缺帧、协议字段对不上、3D 页面打不开——
 * 一律登记成"缺口"，并在界面上画出来。回退成占位/空屏会让人以为已经迁完了，
 * 这正是这次排查里最贵的一类假象（空图标方块、无底卡片、空白政策卡）。
 *
 * 只有"确实允许缺失"的情形才可以不登记，且必须在调用点上写明理由。
 */
export type GapKind = "asset" | "frame" | "field" | "stage" | "protocol";

export interface Gap {
  kind: GapKind;
  /** 出问题的位置，写成 组件/文件:意图，例如 "AssetImage" / "shop:card" */
  where: string;
  /** 期望有什么（通常是 URL、帧名、字段名） */
  expected: string;
  /** 实际拿到的是什么 */
  got?: string;
  /** 基线出处，能指到就指 */
  source?: string;
  at: number;
}

const MAX = 200;
const gaps: Gap[] = [];
const listeners = new Set<() => void>();
let version = 0;

export function reportGap(gap: Omit<Gap, "at">) {
  // 同一条缺口只记一次，避免一屏几十张卡刷屏
  if (gaps.some((g) => g.kind === gap.kind && g.where === gap.where && g.expected === gap.expected)) return;
  gaps.push({ ...gap, at: Date.now() });
  if (gaps.length > MAX) gaps.shift();
  version += 1;
  console.error("[迁移缺口]", gap.kind, gap.where, "期望:", gap.expected, "实际:", gap.got ?? "(缺失)", gap.source ?? "");
  for (const l of listeners) l();
}

export function gapSnapshot() {
  return gaps;
}

export function gapVersion() {
  return version;
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useGaps(): Gap[] {
  useSyncExternalStore(subscribe, gapSnapshot, gapSnapshot);
  return gaps;
}

/** 清空（测试/探针用）。 */
export function clearGaps() {
  gaps.length = 0;
  version += 1;
  for (const l of listeners) l();
}
