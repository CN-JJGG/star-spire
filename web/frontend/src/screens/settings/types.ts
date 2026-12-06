/**
 * 启动器偏好：字段名与 Config/slay_display.json 完全一致（slay_display.DEFAULTS）。
 * normalize() 逐条照抄 slay_display.normalize()；keyName() 照抄 slay_console.key_name()。
 * 落盘键 slay.settings.v1（Kivy 写的是 Config/slay_display.json）。
 */

export const RESOLUTIONS = [
  "1024x768",
  "1280x720",
  "1280x800",
  "1366x768",
  "1600x900",
  "1920x1080",
  "2560x1440",
  "3840x2160",
] as const;

export const FPS_OPTIONS = [30, 60, 90, 120, 144, 165, 240] as const;

export const WINDOW_MODES = [
  { key: "windowed", label: "settings.windowMode.windowed" },
  { key: "borderless", label: "settings.windowMode.borderless" },
  { key: "fullscreen", label: "settings.windowMode.fullscreen" },
] as const;
export type WindowMode = (typeof WINDOW_MODES)[number]["key"];

export const THEMES = [
  { key: "terran", label: "settings.theme.terran" },
  { key: "zerg", label: "settings.theme.zerg" },
  { key: "protoss", label: "settings.theme.protoss" },
] as const;
export type Theme = (typeof THEMES)[number]["key"];

export const HOTKEYS = [
  { key: "menu_hotkey", label: "settings.hotkey.menu" },
  { key: "inventory_hotkey", label: "settings.hotkey.inventory" },
  { key: "shop_hotkey", label: "settings.hotkey.shop" },
  { key: "console_hotkey", label: "settings.hotkey.console" },
] as const;
export type HotkeyField = (typeof HOTKEYS)[number]["key"];

export interface SlaySettings {
  resolution: string;
  fps: number;
  window_mode: WindowMode;
  theme: Theme;
  effects: boolean;
  sound: boolean;
  volume: number;
  bgm_volume: number;
  console_hotkey: string;
  menu_hotkey: string;
  inventory_hotkey: string;
  shop_hotkey: string;
  /** Kivy：启动器设置页「开发者」分组的复选框（slay_launcher.py:1223-1226），写进 slay_config 的 developer_mode。 */
  developer_mode: boolean;
  /** 「开发者」分组的另两项（原 setup_controls 已删）；键名与 run.json 一致。 */
  developer_events_enabled: boolean;
  developer_skip_battles: boolean;
}

/** slay_display.DEFAULTS 逐字照抄。 */
export const DEFAULTS: SlaySettings = {
  resolution: "1280x800",
  fps: 60,
  window_mode: "windowed",
  theme: "terran",
  effects: true,
  sound: true,
  volume: 32,
  bgm_volume: 20,
  console_hotkey: "f10",
  menu_hotkey: "escape",
  inventory_hotkey: "f2",
  shop_hotkey: "f3",
  developer_mode: false,
  developer_events_enabled: false,
  developer_skip_battles: false,
};

export const SETTINGS_KEY = "slay.settings.v1";

/** 落盘后广播：背景音乐订阅它重读同一份 localStorage（session/useBgm.ts）。 */
export const SETTINGS_EVENT = "slay:settings";

/** slay_display.normalize 的正则：修饰键 + F1–F12 / 字母数字 / backquote。 */
const HOTKEY = /^(?:(?:ctrl|alt|shift)\+)*(?:f(?:[1-9]|1[0-2])|[a-z0-9]|backquote)$/;

export function normalize(values: Partial<SlaySettings> | null | undefined): SlaySettings {
  const out: SlaySettings = { ...DEFAULTS, ...(values ?? {}) };
  if (!(RESOLUTIONS as readonly string[]).includes(out.resolution)) out.resolution = DEFAULTS.resolution;
  if (!(FPS_OPTIONS as readonly number[]).includes(out.fps)) out.fps = DEFAULTS.fps;
  if (!WINDOW_MODES.some((mode) => mode.key === out.window_mode)) out.window_mode = DEFAULTS.window_mode;
  if (!THEMES.some((theme) => theme.key === out.theme)) out.theme = DEFAULTS.theme;
  for (const key of ["volume", "bgm_volume"] as const) {
    const value = out[key];
    out[key] = typeof value === "number" && Number.isFinite(value) ? Math.max(0, Math.min(100, Math.trunc(value))) : DEFAULTS[key];
  }
  for (const key of ["effects", "sound", "developer_mode", "developer_events_enabled", "developer_skip_battles"] as const) {
    if (typeof out[key] !== "boolean") out[key] = DEFAULTS[key];
  }
  for (const { key } of HOTKEYS) {
    const value = String(out[key]).toLowerCase();
    const valid = HOTKEY.test(value);
    const allowed =
      (valid && (value.startsWith("f") || value.includes("ctrl+") || value.includes("alt+"))) ||
      (key === "menu_hotkey" && value === "escape");
    out[key] = allowed ? value : DEFAULTS[key];
  }
  return out;
}

export function load(): SlaySettings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    if (!raw) return { ...DEFAULTS };
    const parsed: unknown = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? normalize(parsed as Partial<SlaySettings>) : { ...DEFAULTS };
  } catch {
    return { ...DEFAULTS };
  }
}

export function save(values: SlaySettings): void {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(normalize(values)));
  } catch {
    // 隐私模式或配额用满：不落盘，也不拦路。
  }
  window.dispatchEvent(new Event(SETTINGS_EVENT));
}

/** slay_console.key_name：F1–F12 / 字母 / 数字 / backquote，修饰键按 ctrl、alt、shift 顺序拼。 */
export function keyName(event: KeyboardEvent): string | null {
  const code = event.code;
  let name = "";
  if (/^Key[A-Z]$/.test(code)) name = code.slice(3).toLowerCase();
  else if (/^Digit[0-9]$/.test(code)) name = code.slice(5);
  else if (/^F(?:[1-9]|1[0-2])$/.test(code)) name = code.toLowerCase();
  else if (code === "Backquote") name = "backquote";
  if (!name) return null;
  const mods = ["ctrl", "alt", "shift"].filter((mod) =>
    mod === "ctrl" ? event.ctrlKey : mod === "alt" ? event.altKey : event.shiftKey,
  );
  // 只有 ctrl/alt 组合或单独的 F 键可用（slay_console.key_name）。
  if (!event.ctrlKey && !event.altKey && !/^f(?:[1-9]|1[0-2])$/.test(name)) return null;
  return [...mods, name].join("+");
}
