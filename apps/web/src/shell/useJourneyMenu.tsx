import { useEffect, useRef } from "react";
import { useSession } from "../session/client";
import { HudMenu, type HudMenuItem } from "../ui";
import { overlay } from "../ui/overlay";

interface JourneyMenuOptions {
  journey?: { running: boolean; onSaves?: () => void };
  onSettings?: () => void;
  onConsole?: () => void;
  onReturnHome?: () => void;
  shortcut?: boolean;
  dismissFirst?: () => void;
}

/** OptionsDialog.cs:140-155 / :183-193 —— 指挥官页和旅程共用菜单；浮窗栈先处理 Esc。 */
export function useJourneyMenu({ journey, onSettings, onConsole, onReturnHome, shortcut = true, dismissFirst }: JourneyMenuOptions) {
  const { send } = useSession();
  const openMenu = () => {
    overlay.push({
      title: "菜单",
      bare: true,
      width: 420,
      height: 520,
      render: (handle) => {
        const then = (action: () => void) => () => {
          handle.close();
          action();
        };
        const { onSaves } = journey ?? {};
        const items: HudMenuItem[] = [
          { key: "resume", tone: "hero", label: "继续旅程", sub: "RESUME", run: handle.close },
          ...(onSettings ? [{ key: "settings", label: "设置", sub: "SETTINGS", run: then(onSettings) }] : []),
          ...(journey
            ? [{ key: "save", label: "手动存档", sub: "SAVE", disabled: journey.running, run: then(() => send({ action: "save_prompt" })) }]
            : []),
          ...(journey && onSaves ? [{ key: "saves", label: "读取分存档", sub: "LOAD", disabled: journey.running, run: then(onSaves) }] : []),
          ...(onConsole ? [{ key: "console", label: "运行日志", sub: "LOG", run: then(onConsole) }] : []),
          {
            key: "home",
            tone: "danger",
            label: journey ? "保存并返回主菜单" : "返回主菜单",
            sub: journey ? "SAVE & EXIT" : "EXIT",
            run: then(onReturnHome ?? (() => send({ action: "close" }))),
          },
        ];
        return <HudMenu title="菜单" meta="ESC" items={items} />;
      },
    });
  };

  const onEscape = useRef(openMenu);
  onEscape.current = dismissFirst ?? openMenu;
  useEffect(() => {
    if (!shortcut) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.repeat || overlay.size > 0) return;
      event.preventDefault();
      onEscape.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcut]);
  return openMenu;
}
