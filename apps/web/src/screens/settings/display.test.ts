import { afterEach, expect, it } from "vitest";
import {
  acceptedKey,
  applyDisplay,
  CONTROL_SCALES,
  controlScaleTitle,
  DEFAULT_DISPLAY,
  DEFAULT_KEYS,
  gesture,
  keyLabel,
  normalizeControlScale,
  readDisplay,
  writeDisplay,
} from "./display";

/** applyDisplay 会改 :root 的变量与模块里的当前值，别让缩放状态漏到别的用例。 */
afterEach(() => {
  applyDisplay(DEFAULT_DISPLAY);
});

it("控制台默认热键是 ~ 对应的 Backquote 物理键", () => {
  expect(DEFAULT_KEYS.console_hotkey).toBe("backquote");
  expect(readDisplay({}).keys.console_hotkey).toBe("backquote");
  expect(acceptedKey("console_hotkey", "backquote")).toBe(true);
  expect(acceptedKey("shop_hotkey", "backquote")).toBe(false);
});

it("Backquote 在任意输入法/键盘布局下都归一到 backquote，Shift 不改变它", () => {
  expect(gesture({ key: "`", code: "Backquote", ctrlKey: false, altKey: false, shiftKey: false })).toBe("backquote");
  expect(gesture({ key: "~", code: "Backquote", ctrlKey: false, altKey: false, shiftKey: true })).toBe("backquote");
  expect(gesture({ key: "·", code: "Backquote", ctrlKey: false, altKey: false, shiftKey: false })).toBe("backquote");
  expect(gesture({ key: "～", code: "Backquote", ctrlKey: false, altKey: false, shiftKey: true })).toBe("backquote");
  expect(gesture({ key: "Process", code: "Backquote", ctrlKey: false, altKey: false, shiftKey: false })).toBe("backquote");
  expect(gesture({ key: "Process", code: "Backquote", ctrlKey: true, altKey: false, shiftKey: false })).toBe("ctrl+backquote");
  expect(keyLabel("backquote")).toBe("~");
  expect(keyLabel("ctrl+backquote")).toBe("CTRL+~");
});

it("旧配置里显式设置的 f10 仍然有效", () => {
  expect(readDisplay({ console_hotkey: "f10" }).keys.console_hotkey).toBe("f10");
  expect(readDisplay({ console_hotkey: "backquote" }).keys.console_hotkey).toBe("backquote");
});

it("控件尺寸默认 100，档位内的数字与数字字符串都收", () => {
  expect(DEFAULT_DISPLAY.controlScale).toBe(100);
  expect(readDisplay({}).controlScale).toBe(100);
  for (const scale of CONTROL_SCALES) {
    expect(readDisplay({ control_scale: scale }).controlScale).toBe(scale);
    expect(readDisplay({ control_scale: String(scale) }).controlScale).toBe(scale);
  }
  expect(controlScaleTitle(90)).toBe("紧凑 90%");
  expect(controlScaleTitle(100)).toBe("标准 100%");
  expect(controlScaleTitle(115)).toBe("大 115%");
  expect(controlScaleTitle(130)).toBe("特大 130%");
  expect(controlScaleTitle(150)).toBe("超大 150%");
});

it("控件尺寸认不出的值（越界 / 非档位 / 非数字）回落 100", () => {
  for (const raw of [0, 80, 120, 137, 200, -100, 1.15, "120", "huge", "", null, undefined, true, {}]) {
    expect(readDisplay({ control_scale: raw }).controlScale).toBe(100);
    expect(normalizeControlScale(raw as number)).toBe(100);
  }
  expect(normalizeControlScale(130)).toBe(130);
});

it("writeDisplay 写回 control_scale，文件里已有的其它键保留", () => {
  const written = writeDisplay({ ...DEFAULT_DISPLAY, controlScale: 130 }, { control_scale: 90, unknown_key: "保留" });
  expect(written.control_scale).toBe(130);
  expect(written.unknown_key).toBe("保留");
  // 写出去的配置读回来还是同一档
  expect(readDisplay(written).controlScale).toBe(130);
  // 其它字段的读写不受影响
  expect(written.volume).toBe(DEFAULT_DISPLAY.volume);
  expect(written.bgm_volume).toBe(DEFAULT_DISPLAY.music);
});

it("applyDisplay 把控件尺寸写进 --ss-control-scale，回到默认档写回 1", () => {
  const scaleVar = () => document.documentElement.style.getPropertyValue("--ss-control-scale");
  applyDisplay({ ...DEFAULT_DISPLAY, controlScale: 115 });
  expect(scaleVar()).toBe("1.15");
  applyDisplay({ ...DEFAULT_DISPLAY, controlScale: 90 });
  expect(scaleVar()).toBe("0.9");
  applyDisplay({ ...DEFAULT_DISPLAY, controlScale: 150 });
  expect(scaleVar()).toBe("1.5");
  applyDisplay(DEFAULT_DISPLAY);
  expect(scaleVar()).toBe("1");
  // 认不出的档位按标准档处理，不把界面缩成奇怪的比例
  applyDisplay({ ...DEFAULT_DISPLAY, controlScale: 137 });
  expect(scaleVar()).toBe("1");
});

it("星际争霸显示模式默认全屏无边框，支持窗口化/全屏无边框/全屏并兼容旧布尔配置", () => {
  expect(DEFAULT_DISPLAY.gameDisplayMode).toBe("borderless");
  expect(readDisplay({}).gameDisplayMode).toBe("borderless");
  expect(readDisplay({ game_display_mode: "windowed" }).gameDisplayMode).toBe("windowed");
  expect(readDisplay({ game_display_mode: "borderless" }).gameDisplayMode).toBe("borderless");
  expect(readDisplay({ game_display_mode: "fullscreen" }).gameDisplayMode).toBe("fullscreen");
  expect(readDisplay({ game_fullscreen: true }).gameDisplayMode).toBe("borderless");
  expect(readDisplay({ game_fullscreen: "true" }).gameDisplayMode).toBe("borderless");
  expect(readDisplay({ game_fullscreen: false }).gameDisplayMode).toBe("windowed");
  expect(readDisplay({ game_fullscreen: "false" }).gameDisplayMode).toBe("windowed");
  expect(readDisplay({ game_windowed: true }).gameDisplayMode).toBe("windowed");
  expect(readDisplay({ game_windowed: false }).gameDisplayMode).toBe("borderless");
  // 新键优先于旧布尔键。
  expect(readDisplay({ game_display_mode: "borderless", game_windowed: true, game_fullscreen: false }).gameDisplayMode).toBe("borderless");

  const borderless = writeDisplay(DEFAULT_DISPLAY, { unknown_key: "保留" });
  expect(borderless).toMatchObject({ game_display_mode: "borderless", game_fullscreen: true, game_windowed: false, unknown_key: "保留" });
  expect(readDisplay(borderless).gameDisplayMode).toBe("borderless");
  const full = writeDisplay({ ...DEFAULT_DISPLAY, gameDisplayMode: "fullscreen" }, { unknown_key: "保留" });
  expect(full).toMatchObject({ game_display_mode: "fullscreen", game_fullscreen: true, game_windowed: false, unknown_key: "保留" });
  expect(readDisplay(full).gameDisplayMode).toBe("fullscreen");
  const windowed = writeDisplay({ ...DEFAULT_DISPLAY, gameDisplayMode: "windowed" }, { unknown_key: "保留" });
  expect(windowed).toMatchObject({ game_display_mode: "windowed", game_fullscreen: false, game_windowed: true, unknown_key: "保留" });
  expect(readDisplay(windowed).gameDisplayMode).toBe("windowed");
});

it("既有字段的解析不变：volume / bgm_volume 按 0-100 夹紧，fps 只认 RATES", () => {
  const value = readDisplay({ volume: "55", bgm_volume: 130, fps: 144, sound: false });
  expect(value.volume).toBe(55);
  expect(value.music).toBe(100);
  expect(value.fps).toBe(144);
  expect(value.sound).toBe(false);
  expect(readDisplay({ volume: -10, fps: 61 })).toMatchObject({ volume: 0, fps: 60 });
});
