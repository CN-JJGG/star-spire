import { useSyncExternalStore } from "react";
import { DEFAULT_DRAFT } from "./types";
import type { SetupDraft } from "./types";

/**
 * 旅程草稿：旅程设置（?screen=setup）与选指挥官（?screen=commander）共用一份。
 * 两个屏是同一张表单的两页（Kivy slay_theme.py:536 的 flow_caption），
 * 返回修改地图种子/存档名时不能丢已经填好的内容。
 */
let current: SetupDraft = DEFAULT_DRAFT;
const listeners = new Set<() => void>();

export function setDraft(next: Partial<SetupDraft> | ((prev: SetupDraft) => SetupDraft)) {
  current = typeof next === "function" ? next(current) : { ...current, ...next };
  for (const listener of listeners) listener();
}

export function useDraft(): SetupDraft {
  return useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    () => current,
  );
}
