import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { gesture, isEditableTarget, useDisplay } from "../screens/settings/display";
import { useSession } from "../session/client";
import { HudMenu, type HudMenuItem } from "../ui";
import { overlay } from "../ui/overlay";
import { showNotice } from "../ui/notify";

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
  const { send, close } = useSession();
  const navigate = useNavigate();
  const returning = useRef(false);
  const saveAndReturn = async () => {
    if (returning.current) return;
    returning.current = true;
    try {
      await close();
      if (onReturnHome) onReturnHome();
      else navigate("/home");
    } catch (error) {
      showNotice(error instanceof Error ? error.message : String(error), "无法确认保存并退出");
    } finally {
      returning.current = false;
    }
  };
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
            run: then(journey ? saveAndReturn : onReturnHome ?? (() => send({ action: "close" }))),
          },
        ];
        return <HudMenu title="菜单" meta="ESC" items={items} />;
      },
    });
  };

  const { pathname } = useLocation();
  const { keys: bindings } = useDisplay();

  const current = useRef({ menu: openMenu, onConsole, journey, dismissFirst });
  current.current = { menu: openMenu, onConsole, journey, dismissFirst };
  useEffect(() => {
    if (!shortcut) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat || event.metaKey || overlay.size) return;
      const key = gesture(event);
      if (!key) return;
      const actions = current.current;
      if (key !== "escape" && isEditableTarget(event.target)) return;
      // 菜单/返回键在输入法组合状态下不抢占输入；控制台热键（默认 `~` 物理键）不受输入法影响。
      if (!event.isComposing && (key === "escape" || key === bindings.menu_hotkey)) {
        event.preventDefault();
        (actions.dismissFirst ?? actions.menu)();
        return;
      }
      if (actions.dismissFirst) return;
      if (key === bindings.console_hotkey && actions.onConsole) {
        event.preventDefault();
        actions.onConsole();
        return;
      }
      if (event.isComposing) return;
      // Keep the same navigation gates as the dock. Do not skip an encounter
      // or enter the shop again while it is already showing an offer.
      const session = /^(\/session\/[^/]+)\/(route|inventory|shop|facility|mengsk)(?:\/|$)/.exec(pathname);
      if (!session || !actions.journey || actions.journey.running) return;
      const target = key === bindings.inventory_hotkey ? "inventory" : key === bindings.shop_hotkey ? "shop" : null;
      if (!target) return;
      event.preventDefault();
      if (target !== session[2]) navigate(`${session[1]}/${target}`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shortcut, bindings, pathname, navigate]);
  return openMenu;
}
