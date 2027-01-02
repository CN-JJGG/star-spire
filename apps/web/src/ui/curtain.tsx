import { useEffect, useSyncExternalStore } from "react";
import { useLocation } from "react-router-dom";
import { frames, useLatest } from "../session/store";
import { motion } from "./anim";
import { LoadingProgress } from "./loading";
import "./hud.css";

/**
 * 进局幕布 —— 生成完毕到星图出帧之间盖的一层不透明幕。
 *
 * 盖住的是「选人页一下子换成星图」这一下：cover() 先淡入到全不透明（resolve 之后才换屏，
 * 换屏那一帧就不会露出来），等星图首帧到了、并且至少停留 HOLD_MS 预加载之后，幕布才淡出，
 * 露出已经画好的界面。换了屏却没进到局内（会话没起来、被送回首页）或迟迟没有首帧时自动放行，
 * 免得把提示盖在幕布底下。
 */
const FADE_IN_MS = 240;
const HOLD_MS = 500;
const PATIENCE_MS = 8000;

interface CurtainState {
  on: boolean;
  /** 盖上的时刻：预加载时间从这儿算起。 */
  since: number;
  /** 盖上时所在的路径，以及当时那份星图帧 —— 只认之后新到的那一份。 */
  origin: string;
  route: unknown;
}

let state: CurtainState = { on: false, since: 0, origin: "", route: null };
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export const curtain = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): CurtainState {
    return state;
  },
  /** 淡入到全不透明后 resolve：调用方等它回来再换屏。 */
  cover(): Promise<void> {
    if (!state.on) {
      state = { on: true, since: Date.now(), origin: window.location.pathname, route: frames.getSnapshot().route };
      emit();
    }
    return motion.enabled ? new Promise((done) => window.setTimeout(done, FADE_IN_MS)) : Promise.resolve();
  },
  /** 立刻开始淡出。 */
  reveal() {
    if (!state.on) return;
    state = { on: false, since: 0, origin: "", route: null };
    emit();
  },
};

export function CurtainHost() {
  const { on } = useSyncExternalStore(curtain.subscribe, curtain.getSnapshot, curtain.getSnapshot);
  const { pathname } = useLocation();
  const route = useLatest("route");
  useEffect(() => {
    if (!on) return;
    if (pathname !== state.origin && !pathname.startsWith("/session/")) {
      curtain.reveal();
      return;
    }
    const ready = !!route && route !== state.route;
    const timer = window.setTimeout(curtain.reveal, ready ? Math.max(0, state.since + HOLD_MS - Date.now()) : PATIENCE_MS);
    return () => window.clearTimeout(timer);
  }, [on, pathname, route]);
  return (
    <div className="ss-curtain" data-on={on ? "" : undefined} aria-hidden={!on}>
      <LoadingProgress fallback="正在进入群岛…" />
    </div>
  );
}
