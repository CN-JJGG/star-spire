import { expect, it } from "vitest";
import { acceptedKey, DEFAULT_KEYS, gesture, keyLabel, readDisplay } from "./display";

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
