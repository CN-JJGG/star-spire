import { useEffect, useState } from "react";
import { t, useLang } from "../../i18n";
import { Button } from "../../ui/Button";
import { DEFAULTS, HOTKEYS, keyName } from "./types";
import type { HotkeyField, SlaySettings } from "./types";
import "./hotkeys.css";

/**
 * 快捷键页签，照 slay_display.open_settings 的 hotkeys 页重建（:157,168-171,196-198）：
 * 一行一项，行高 72、间距 12；标签 13/高 20 在按钮上方，按钮占满整行、高 48。
 * 捕获照 :199-215：点按钮进捕获；Esc 只取消，捕获菜单键时固定写 'escape'（:206-208）；
 * 与其它键重复时按钮显示「此键已被占用」并继续等待（:212-214）；
 * 可用键集由 slay_console.key_name 决定（:97-103），types.keyName 已照抄。
 * Kivy 没有「恢复默认」按钮（只在 normalize 里回退 DEFAULTS，:22-25），这里补一个显式入口。
 *
 * 作用域按实际绑定处标注，不是猜的：
 * - 菜单 slay_theme.py:571-577 —— 任何页面，弹层（ModalView）打开时不响应；Esc 始终有效。
 * - 控制台 slay_console.py:131-134 —— 任何页面，弹层（Popup）打开时不响应。
 * - 背包 / 商店 slay_theme.py:579-587 —— 仅旅程进行中（state_ready 且未在启动游戏），
 *   商店另需商队已开放且商店未打开。
 */
const SCOPE: Record<HotkeyField, readonly [string, string]> = {
  menu_hotkey: ["全局 · 弹层内不响应", "Global · off in dialogs"],
  inventory_hotkey: ["仅旅程进行中", "In a journey only"],
  shop_hotkey: ["旅程中 · 商队开放", "In a journey · caravan"],
  console_hotkey: ["全局 · 弹层内不响应", "Global · off in dialogs"],
};

export function Hotkeys({ value, onChange }: {
  value: SlaySettings;
  /** 写进设置页的草稿；「应用」才落盘（slay_display.py:235-242）。 */
  onChange: (patch: Partial<SlaySettings>) => void;
}) {
  const lang = useLang();
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const [capturing, setCapturing] = useState<HotkeyField | null>(null);
  const [taken, setTaken] = useState(false);

  useEffect(() => {
    if (!capturing) return;
    const onKey = (event: KeyboardEvent) => {
      // 捕获期间按键全归按钮，别漏到页面（Kivy 的 capture_key 恒返回 True，:215）。
      event.preventDefault();
      if (event.key === "Escape") {
        if (capturing === "menu_hotkey") onChange({ menu_hotkey: "escape" });
        setCapturing(null);
        setTaken(false);
        return;
      }
      const name = keyName(event);
      if (!name) return;
      if (HOTKEYS.some((item) => item.key !== capturing && value[item.key] === name)) {
        setTaken(true);
        return;
      }
      onChange({ [capturing]: name } as Partial<SlaySettings>);
      setCapturing(null);
      setTaken(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [capturing, value, onChange]);

  const reset = () => {
    setCapturing(null);
    setTaken(false);
    onChange({
      menu_hotkey: DEFAULTS.menu_hotkey,
      inventory_hotkey: DEFAULTS.inventory_hotkey,
      shop_hotkey: DEFAULTS.shop_hotkey,
      console_hotkey: DEFAULTS.console_hotkey,
    });
  };

  return (
    <div className="settings__page">
      {HOTKEYS.map((item) => (
        <div className="settings__field" key={item.key}>
          <div className="hotkeys__caption">
            <span className="settings__label">{t(item.label)}</span>
            <span className="hotkeys__scope">{L(...SCOPE[item.key])}</span>
          </div>
          <Button
            className={`settings__hotkey hotkeys__key${capturing === item.key ? " is-capturing" : ""}`}
            onClick={() => {
              setCapturing(item.key);
              setTaken(false);
            }}
          >
            {capturing === item.key
              ? t(taken ? "settings.hotkey.taken" : "settings.hotkey.press")
              : value[item.key].toUpperCase()}
          </Button>
        </div>
      ))}
      <div className="hotkeys__actions">
        <Button className="hotkeys__reset" onClick={reset}>
          {t("ui.resetShortcuts")}
        </Button>
      </div>
    </div>
  );
}
