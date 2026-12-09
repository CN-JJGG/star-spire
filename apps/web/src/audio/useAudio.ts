import { useEffect, useMemo, useSyncExternalStore } from "react";
import { CommandDeck, deck as singleton, type ClickCue } from "./deck";

/**
 * 单例 deck 的 React 外壳：屏幕只拿 useAudio()，不各建一堆 <audio>。
 * 某个屏要自己的实例（预览音、测试）时用 useAudioDeck(createDeck(base))。
 */
let resolved = singleton;
const listeners = new Set<() => void>();
let version = 0;

const bump = () => {
  version += 1;
  for (const l of listeners) l();
};

/** 换掉全局实例（热更新 / 测试）。 */
export function setAudioDeck(next: CommandDeck) {
  resolved = next;
  bump();
}

export function getAudioDeck(): CommandDeck {
  return resolved;
}

/** WPF 里是直接调方法；这里用版本号让 muted 这类读值能跟着刷新。 */
function useDeck(own?: CommandDeck): CommandDeck {
  const target = own ?? resolved;
  useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => version,
    () => version,
  );
  return target;
}

/** 屏幕用的入口 —— 与 CommandDeck 的公开方法一一对应。 */
export interface UseAudio {
  click(cue: ClickCue): void;
  setRace(race: string): void;
  setTheme(theme: string): void;
  setLevels(effects: boolean, fxVolume: number, musicVolume: number): void;
  setActive(active: boolean): void;
  setBattle(battle: boolean): void;
  toggle(): void;
  readonly muted: boolean;
}

export function useAudio(): UseAudio {
  const target = useDeck();
  return useMemo<UseAudio>(
    () => ({
      click: (cue) => target.click(cue),
      setRace: (race) => {
        target.setRace(race);
        bump();
      },
      setTheme: (theme) => {
        target.setTheme(theme);
        bump();
      },
      setLevels: (effects, fx, music) => {
        target.setLevels(effects, fx, music);
        bump();
      },
      setActive: (active) => {
        target.setActive(active);
        bump();
      },
      setBattle: (battle) => {
        target.setBattle(battle);
        bump();
      },
      toggle: () => {
        target.toggle();
        bump();
      },
      get muted() {
        return target.muted;
      },
    }),
    [target],
  );
}

/** 读 levels / config、或挂自己的实例时用。 */
export function useAudioDeck(own?: CommandDeck): CommandDeck {
  return useDeck(own);
}

/**
 * 窗口焦点 = SetActive（BridgeWindow.xaml.cs:26-27）；首次按下鼠标放行一次 BGM（浏览器自动播放策略）。
 * App.tsx 与 src/ui/** 不由本模块维护，这里只导出，由接入方挂进树里。
 */
export function AudioHost() {
  const audio = useDeck();
  useEffect(() => {
    const host = (window as { chrome?: { webview?: EventTarget & { postMessage(value: string): void } } }).chrome?.webview;
    let hostActive: boolean | undefined;
    const sync = () => audio.setActive(!document.hidden && (hostActive ?? document.hasFocus()));
    const onHostMessage = ({ data }: MessageEvent) => {
      if (data?.type !== "audio-focus" || typeof data.active !== "boolean") return;
      hostActive = data.active;
      sync();
    };
    const gesture = () => audio.resume();
    window.addEventListener("focus", sync);
    window.addEventListener("blur", sync);
    document.addEventListener("visibilitychange", sync);
    window.addEventListener("mousedown", gesture, { capture: true });
    host?.addEventListener("message", onHostMessage as EventListener);
    host?.postMessage("audio-focus-ready");
    sync();
    if (!audio.levels.ready) {
      const { theme, effects, volume, music } = audio.config;
      audio.loadAudio(theme, effects, volume, music);
    }
    return () => {
      window.removeEventListener("focus", sync);
      window.removeEventListener("blur", sync);
      document.removeEventListener("visibilitychange", sync);
      window.removeEventListener("mousedown", gesture, { capture: true });
      host?.removeEventListener("message", onHostMessage as EventListener);
      audio.setActive(false);
    };
  }, [audio]);
  return null;
}
