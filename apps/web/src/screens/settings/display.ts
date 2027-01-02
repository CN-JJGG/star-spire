import { useSyncExternalStore } from "react";
import { getAudioDeck } from "../../audio/useAudio";
import { motion } from "../../ui/anim";
import type { GameDisplayMode } from "../../protocol/actions";

/**
 * DisplayOptions.cs:9-59 —— 画面选项（分辨率 / 显示模式 / 主题 / 帧率 / 音量 / 快捷键）。
 * 字段名、默认值与校验逐条照抄；落盘走 /api/config/slay_display（DisplayOptions.cs:39-45、117）。
 */

/** DisplayOptions.cs:11 */
export const RESOLUTIONS = [
  "1024x768",
  "1280x720",
  "1280x800",
  "1366x768",
  "1600x900",
  "1920x1080",
  "2560x1440",
  "3840x2160",
];

/** DisplayOptions.cs:12 —— 帧率上限可选值 */
export const RATES = [30, 60, 90, 120, 144, 165, 240];

/** DisplayOptions.cs:13 —— 字段顺序即 OptionsDialog.cs:78-79 的行序 */
export const BINDINGS = ["menu_hotkey", "inventory_hotkey", "shop_hotkey", "console_hotkey"] as const;
export type Binding = (typeof BINDINGS)[number];

/**
 * Web 端新增（基线没有这一项）：控件尺寸档位，整数百分比。
 * 大屏上按钮/输入框偏小的补充开关；100 = 标准，其余档位写入 --ss-control-scale 供各控件尺寸 calc 缩放。
 */
export const CONTROL_SCALES = [90, 100, 115, 130, 150] as const;

/** 档位名（设置页下拉里的可见标签，与档位一一对应）。 */
const CONTROL_SCALE_NAMES: Record<number, string> = {
  90: "紧凑",
  100: "标准",
  115: "大",
  130: "特大",
  150: "超大",
};

/** 认不出的档位一律回落 100 —— readDisplay 与 applyDisplay 共用同一条判据。 */
export function normalizeControlScale(value: number): number {
  return (CONTROL_SCALES as readonly number[]).includes(value) ? value : 100;
}

/** 设置页「控件尺寸」下拉的显示文案，如「特大 130%」。 */
export function controlScaleTitle(scale: number): string {
  const name = CONTROL_SCALE_NAMES[scale];
  return name ? name + " " + scale + "%" : scale + "%";
}

export type Mode = "windowed" | "borderless" | "fullscreen";
export type Theme = "terran" | "zerg" | "protoss";
const MODES: readonly Mode[] = ["windowed", "borderless", "fullscreen"];
const THEMES: readonly Theme[] = ["terran", "zerg", "protoss"];
export const GAME_DISPLAY_MODES: readonly GameDisplayMode[] = ["windowed", "borderless", "fullscreen"];
export const gameDisplayModeTitle = (mode: GameDisplayMode) =>
  mode === "windowed" ? "窗口化" : mode === "borderless" ? "全屏无边框" : "全屏";

export interface DisplayOptions {
  resolution: string;
  mode: Mode;
  theme: Theme;
  fps: number;
  volume: number;
  music: number;
  effects: boolean;
  sound: boolean;
  gameDisplayMode: GameDisplayMode;
  keys: Record<Binding, string>;
  /** Web 端新增：控件尺寸百分比，取值见 CONTROL_SCALES，落盘键 control_scale。 */
  controlScale: number;
}

/** DisplayOptions.cs:17 —— 快捷键默认值 */
export const DEFAULT_KEYS: Record<Binding, string> = {
  menu_hotkey: "escape",
  inventory_hotkey: "f2",
  shop_hotkey: "f3",
  console_hotkey: "backquote",
};

/** DisplayOptions.cs:14-16 —— 其余字段的初始值 */
export const DEFAULT_DISPLAY: DisplayOptions = {
  resolution: "1280x800",
  mode: "windowed",
  theme: "terran",
  fps: 60,
  volume: 32,
  music: 20,
  effects: true,
  sound: true,
  gameDisplayMode: "borderless",
  keys: { ...DEFAULT_KEYS },
  controlScale: 100,
};

/** DisplayOptions.cs:35 —— 接受的手势形状；menu_hotkey 另有 escape 特例 */
const KEY_PATTERN =
  /^(?:(?:ctrl|alt|shift)\+)*f(?:[1-9]|1[0-2])$|^(?=.*(?:ctrl|alt)\+)(?:(?:ctrl|alt|shift)\+)+(?:[a-z0-9]|backquote)$/;

/** DisplayOptions.cs:35 */
export function acceptedKey(field: Binding, key: string): boolean {
  // `~` 键（Backquote）允许作为控制台快捷键的单独按键；其余单字母/数字仍需组合键。
  return (field === "menu_hotkey" && key === "escape")
    || (field === "console_hotkey" && key === "backquote")
    || KEY_PATTERN.test(key);
}

/** 设置页展示用的人类可读键名。 */
export function keyLabel(key: string): string {
  return key.replace(/backquote/g, "~").toUpperCase();
}

/** 事件目标是否是可编辑控件（输入框内的按键不触发全局功能键）。 */
export function isEditableTarget(target: EventTarget | null): boolean {
  return target instanceof Element
    && target.closest('input,textarea,select,[contenteditable="true"],[role="textbox"]') !== null;
}

/** DisplayOptions.cs:19-38 —— 读 slay_display.json；认不出的值一律回落到默认。 */
export function readDisplay(json: Record<string, unknown>): DisplayOptions {
  const pick = <T extends string>(key: string, fallback: T, choices: readonly T[]): T => {
    const raw = json[key];
    const text = raw == null ? "" : String(raw);
    return (choices as readonly string[]).includes(text) ? (text as T) : fallback;
  };
  const number = (key: string, fallback: number) => {
    const raw = json[key];
    const value =
      typeof raw === "number" ? Math.trunc(raw) : typeof raw === "string" ? Number.parseInt(raw, 10) : Number.NaN;
    return Number.isFinite(value) ? value : fallback;
  };
  /** DisplayOptions.cs:25 —— bool.TryParse 成功且为 false 才是 false，其余（含缺失、认不出）都是 true。 */
  const flag = (key: string) => !(json[key] === false || String(json[key] ?? "").toLowerCase() === "false");
  const clamp = (value: number) => Math.min(100, Math.max(0, value));

  const keys = { ...DEFAULT_KEYS };
  const claimed = new Set<string>();
  const pending: Binding[] = [];
  for (const field of BINDINGS) {
    const raw = String(json[field] ?? "").trim().toLowerCase();
    const parts = raw.split("+");
    const key = [...["ctrl", "alt", "shift"].filter((part) => parts.includes(part)), parts.at(-1)].join("+");
    if (!acceptedKey(field, raw) || claimed.has(key)) {
      pending.push(field);
      continue;
    }
    keys[field] = key;
    claimed.add(key);
  }
  // Older partial configurations can reuse another action's default.
  // Keep explicit assignments, then choose a free default for every gap.
  for (const field of pending) {
    const free = [DEFAULT_KEYS[field], "f2", "f3", "f10", "f4"]
      .find((key) => acceptedKey(field, key) && !claimed.has(key))!;
    keys[field] = free;
    claimed.add(free);
  }
  const fps = number("fps", 60);
  // 星际争霸 II 启动模式：新键 game_display_mode 优先；旧布尔配置按旧 UI 的默认全屏语义回退到无边框全屏。
  const gameDisplayModeRaw = json["game_display_mode"] == null ? "" : String(json["game_display_mode"]).trim().toLowerCase();
  const legacyWindowed = json["game_windowed"] === true || String(json["game_windowed"] ?? "").trim().toLowerCase() === "true";
  const fullscreenRaw = json["game_fullscreen"];
  const hasFullscreen = fullscreenRaw !== undefined && fullscreenRaw !== null && String(fullscreenRaw).trim() !== "";
  const hasLegacyWindowed = json["game_windowed"] !== undefined && json["game_windowed"] !== null && String(json["game_windowed"]).trim() !== "";
  const gameDisplayMode: GameDisplayMode = (GAME_DISPLAY_MODES as readonly string[]).includes(gameDisplayModeRaw)
    ? gameDisplayModeRaw as GameDisplayMode
    : hasFullscreen
      ? (fullscreenRaw === false || String(fullscreenRaw).trim().toLowerCase() === "false" ? "windowed" : "borderless")
      : hasLegacyWindowed
        ? (legacyWindowed ? "windowed" : "borderless")
        : DEFAULT_DISPLAY.gameDisplayMode;
  return {
    resolution: pick("resolution", DEFAULT_DISPLAY.resolution, RESOLUTIONS),
    mode: pick("window_mode", "windowed", MODES),
    theme: pick("theme", "terran", THEMES),
    fps: RATES.includes(fps) ? fps : 60,
    volume: clamp(number("volume", 32)),
    music: clamp(number("bgm_volume", 20)),
    gameDisplayMode,
    sound: flag("sound"),
    effects: flag("effects"),
    keys,
    // Web 端新增字段：只认 CONTROL_SCALES 里的档位（数字或数字字符串），其余一律回落 100。
    controlScale: normalizeControlScale(number("control_scale", DEFAULT_DISPLAY.controlScale)),
  };
}

/** DisplayOptions.cs:39-45 —— 写回 slay_display.json（base 保留文件里已有的其它键）。 */
export function writeDisplay(value: DisplayOptions, base: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    ...base,
    resolution: value.resolution,
    window_mode: value.mode,
    theme: value.theme,
    fps: value.fps,
    game_display_mode: value.gameDisplayMode,
    game_windowed: value.gameDisplayMode === "windowed",
    game_fullscreen: value.gameDisplayMode !== "windowed",
    volume: value.volume,
    bgm_volume: value.music,
    sound: value.sound,
    effects: value.effects,
    control_scale: value.controlScale,
    ...value.keys,
  };
}

/**
 * DisplayOptions.cs:47-58 —— 把一次按键转成手势字符串。
 * WPF 的 Key.System 与 Keyboard.Modifiers 在浏览器里对应 event.key / ctrlKey / altKey / shiftKey。
 */
export function gesture(event: {
  key: string;
  code?: string;
  ctrlKey: boolean;
  altKey: boolean;
  shiftKey: boolean;
}): string | null {
  if (event.key === "Escape") return "escape"; // :49
  const parts: string[] = [];
  if (event.ctrlKey) parts.push("ctrl"); // :51
  if (event.altKey) parts.push("alt");
  // `~` 键按物理键位识别：任意输入法/键盘布局下 event.key 可能变成 Process、·、～ 等，
  // 只要 code 是 Backquote 就认作 backquote；Shift+Backquote 也归一到同一个键。
  const backquote = event.code === "Backquote"
    || event.key === "`" || event.key === "~" || event.key === "·" || event.key === "～";
  if (backquote) {
    parts.push("backquote");
    return parts.join("+");
  }
  const fn = /^F([1-9]|1[0-2])$/.test(event.key); // :53
  if (!fn && parts.length === 0) return null; // :54
  if (event.shiftKey) parts.push("shift"); // :55
  const key = fn
    ? event.key.toLowerCase()
    : /^[a-zA-Z]$/.test(event.key)
      ? event.key.toLowerCase()
      : /^Digit[0-9]$/.test(event.code ?? "")
        ? event.code!.slice(-1)
      : /^[0-9]$/.test(event.key)
        ? event.key
        : null; // :56
  if (!key) return null;
  parts.push(key);
  return parts.join("+");
}

/** DisplayOptions.cs:81-82 —— Resources["FactionAccent"] 的等价物 */
export const ACCENT: Record<Theme, string> = {
  terran: "#45C2FF",
  zerg: "#C77BEF",
  protoss: "#F5C45C",
};

let applied = DEFAULT_DISPLAY;
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};
export function useDisplay(): DisplayOptions {
  return useSyncExternalStore(subscribe, () => applied);
}

export function applyDisplay(value: DisplayOptions): void {
  const accent = ACCENT[value.theme];
  document.documentElement.style.setProperty("--ss-faction-accent", accent);
  document.documentElement.style.setProperty("--ss-home-command-fg", accent);
  // 控件尺寸：各控件的尺寸规则用 calc(... * var(--ss-control-scale)) 读取。默认档 100 写的是 1，与没设过变量时一致。
  document.documentElement.style.setProperty(
    "--ss-control-scale",
    String(normalizeControlScale(value.controlScale) / 100),
  );
  motion.setEnabled(value.effects);
  const audio = getAudioDeck();
  audio.setTheme(value.theme);
  audio.setLevels(value.sound, value.volume, value.music);
  applied = value;
  listeners.forEach((listener) => listener());
}

type DisplayHost = {
  postMessage(message: unknown): void;
  addEventListener(type: "message", listener: (event: MessageEvent) => void): void;
  removeEventListener(type: "message", listener: (event: MessageEvent) => void): void;
};

let nextRequest = 0;
export async function applyWindowGeometry({ mode, resolution }: DisplayOptions): Promise<void> {
  const host = (window as { chrome?: { webview?: DisplayHost } }).chrome?.webview;
  if (!host) return;

  await new Promise<void>((resolve, reject) => {
    const id = ++nextRequest;
    const finish = (ok: boolean) => {
      window.clearTimeout(timer);
      host.removeEventListener("message", receive);
      if (ok) resolve();
      else reject(new Error("桌面启动器未能应用画面设置。"));
    };
    const receive = ({ data }: MessageEvent) => {
      if (data?.type === "display-applied" && data.id === id) finish(data.ok === true);
    };
    const timer = window.setTimeout(() => finish(false), 3000);
    host.addEventListener("message", receive);
    try {
      host.postMessage({ type: "display-apply", id, mode, resolution });
    } catch {
      finish(false);
    }
  });
}
