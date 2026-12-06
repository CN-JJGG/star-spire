import { useEffect, useRef, useState } from "react";
import { SETTINGS_EVENT, load } from "../screens/settings/types";
import type { SlaySettings } from "../screens/settings/types";
import { useSession } from "./store";

/** 只留播放要用的两项：曲目 = 主题，音量 = bgm_volume。 */
const pick = (settings: SlaySettings) => ({ theme: settings.theme, volume: settings.bgm_volume });

/**
 * 背景音乐：Kivy refresh_music / attach_music（slay_display.py:41-75）在浏览器里的对应。
 * 曲目取 /theme/<theme>.mp3（server.py 的 /theme 只挂 Theme/Music；Kivy 播的是同三条 ogg，slay_display.py:51）；
 * 音量 = bgm_volume / 100（slay_display.py:58），0 就停 —— 与 Kivy 的「0 即静音」（slay_display.py:57）一致。
 * 主题与音量都读设置页落盘的同一份 localStorage，靠 SETTINGS_EVENT 广播刷新。
 *
 * 浏览器自动播放策略：首次用户交互前一次 play() 都不发；被拒、无音频设备、解码失败都静默（不弹窗、不抛）。
 * 未移植「游戏运行时暂停」：Web 协议里还没有「SC2 正在运行」这一帧（docs/parity-final.md §3 D 类）。
 */
export function useBgm() {
  const port = useSession().port;
  const [music, setMusic] = useState(() => pick(load()));
  const audio = useRef<HTMLAudioElement | null>(null);
  const volume = useRef(music.volume);
  const armed = useRef(false);

  // 设置页每落盘一次就广播一次；localStorage 是唯一真源，重读即可。
  useEffect(() => {
    const sync = () => setMusic(pick(load()));
    window.addEventListener(SETTINGS_EVENT, sync);
    return () => window.removeEventListener(SETTINGS_EVENT, sync);
  }, []);

  // 只有 theme 变了才换曲（slay_display.py:45-48 也是 theme 变才换）。
  useEffect(() => {
    const element = new Audio();
    element.loop = true;                              // slay_display.py:53 —— _MUSIC.loop=True
    element.volume = volume.current / 100;
    element.preload = "auto";
    // 打包与后端同源；pnpm dev 下 /theme 不在 vite 反代里，改用 ready 帧给的端口直连。
    element.src = `${port ? `http://${location.hostname}:${port}` : ""}/theme/${music.theme}.mp3`;
    audio.current = element;
    return () => {
      element.pause();
      element.src = "";
      audio.current = null;
    };
  }, [music.theme, port]);

  // 音量与播放/暂停。未解锁（armed=false）时一次 play() 都不发。
  useEffect(() => {
    volume.current = music.volume;
    const element = audio.current;
    if (!element) return;
    element.volume = music.volume / 100;
    if (music.volume === 0) element.pause();
    else if (armed.current) element.play().catch(() => {});
  }, [music.volume, music.theme, port]);

  // 首个用户交互解锁播放器：pointerdown / keydown 任一即可，capture 保证先于页面自己的处理。
  useEffect(() => {
    const unlock = () => {
      armed.current = true;
      const element = audio.current;
      if (element && volume.current > 0) element.play().catch(() => {});
    };
    window.addEventListener("pointerdown", unlock, { once: true, capture: true });
    window.addEventListener("keydown", unlock, { once: true, capture: true });
    return () => {
      window.removeEventListener("pointerdown", unlock, { capture: true });
      window.removeEventListener("keydown", unlock, { capture: true });
    };
  }, []);
}
