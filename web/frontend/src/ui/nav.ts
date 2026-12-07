import { useSyncExternalStore } from "react";

/** 基底屏路由：星图 / 旅程创建 / 选指挥官 / 设置。面板由后端帧驱动，不在这里。 */
export type Screen = "route" | "setup" | "commander" | "settings" | "home";

let current: Screen = (new URLSearchParams(location.search).get("screen") as Screen) || "route";
const listeners = new Set<() => void>();

export function go(screen: Screen) {
  current = screen;
  for (const l of listeners) l();
}

export function useScreen(): Screen {
  return useSyncExternalStore(
    (cb) => { listeners.add(cb); return () => listeners.delete(cb); },
    () => current,
  );
}
