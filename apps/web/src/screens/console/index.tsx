import { makeStyles } from "@fluentui/react-components";
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../session/http";
import { useSession } from "../../session/client";
import { useFrames } from "../../session/store";
import { HudButton } from "../../ui";
import { Input } from "../../ui/monohud";
import { overlay, type OverlayHandle } from "../../ui/overlay";
import { gesture, useDisplay } from "../settings/display";
import { openCommandHelp } from "./help";

/**
 * OptionsDialog.cs:157-174 —— 控制台与运行日志。
 * 基线是叠在主视图上的 ToolWindow("控制台与运行日志",820,520)（OverlayPanel.cs:26-35），不是整屏路由，
 * 所以这里只有 openConsole()：标题 / 面板皮肤 / 17px 内边距都由 OverlayFrame 出（BridgeWindow.xaml:49）。
 * /session/:run/console 仍登记在 PORT-CONTRACT；路由挂上时把浮窗弹出来再把主视图还回去（见下方默认导出）。
 */

/** OptionsDialog.cs:160 —— 日志最多留 650 行 */
const MAX_LINES = 650;

/** OptionsDialog.cs:157-162 —— 逐条拆 \n、逐行 trimEnd、按行封顶 650（空行不进队列）。 */
function appendLines(previous: string[], incoming: string[]): string[] {
  const rows = previous.slice();
  for (const message of incoming) {
    if (!message.trim()) continue;
    for (const row of message.split("\n")) rows.push(row.trimEnd());
  }
  return rows.length > MAX_LINES ? rows.slice(rows.length - MAX_LINES) : rows;
}

const useStyles = makeStyles({
  /**
   * 浮窗的 body（overlay.tsx 的 OverlayFrame）是 auto 高度的弹性盒：不先把它撑满，
   * 下面 flex:1 的日志只会让出标题那一点高度。
   */
  /**
   * 浮窗的 DialogBody 是 Grid「auto auto」、OverlayFrame 的 body 是 auto 高，
   * 所以 100% 没有可参照的高度。浮窗高度由调用方给死（OptionsDialog.cs:165：520），
   * 这里改用视口高度反推：浮窗外边距 36 + 标题（4+9）与 DockPanel 内边距 34。
   */
  // 浮窗按内容收宽；日志区没有固有宽度，所以给一个下限（OptionsDialog.cs:165 的窗口宽 820）
  body: { display: "flex", flexDirection: "column", height: "calc(min(100vh - 36px, 520px) - 72px)", minHeight: 0, minWidth: "740px" },
  /** OptionsDialog.cs:165 —— 窗口内容只有一层 DockPanel Margin 15 */
  root: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0, padding: "15px" },
  /** OptionsDialog.cs:171 logView：普通只读 TextBox（BridgeWindow.xaml:44 的 TextBox 皮肤），不是等宽终端 */
  log: {
    flex: 1,
    minHeight: 0,
    boxSizing: "border-box",
    overflowY: "auto",
    overflowX: "hidden",
    whiteSpace: "pre-wrap",
    overflowWrap: "anywhere",
    background: "var(--ss-input-bg)",
    color: "var(--ss-input-fg)",
    border: "1px solid var(--ss-input-border)",
    padding: "6px 9px",
  },
  /** OptionsDialog.cs:166 —— 底部 DockPanel Height 35 · Margin 0,7,0,0 */
  bottom: { display: "flex", alignItems: "center", gap: "8px", height: "35px", marginTop: "7px" },
});

function ConsoleBody({ handle }: { handle: OverlayHandle }) {
  const s = useStyles();
  const session = useSession();
  const { console: storeLines, consoleCount } = useFrames();
  const [lines, setLines] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const hotkey = useDisplay().keys.console_hotkey;
  const seen = useRef(0);
  const log = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  /** 浮窗句柄每次渲染都是新对象：挂进 ref，键监听才不用反复解绑。 */
  const close = useRef(handle);
  close.current = handle;

  /** OptionsDialog.cs:173 input.Focus() */
  useEffect(() => {
    field.current?.focus();
  }, []);

  /** OptionsDialog.cs:172 —— Esc（浮窗栈负责，OverlayPanel.cs:61-66）或控制台快捷键关窗。 */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat || event.isComposing || event.metaKey ||
          overlay.getSnapshot().stack.at(-1)?.id !== consoleId ||
          event.key === "Escape" || gesture(event) !== hotkey) return;
      event.preventDefault();
      event.stopPropagation();
      close.current.close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [hotkey]);

  /** 帧循环里的 console 帧接到本屏（BridgeWindow.xaml.cs:99 AppendConsole） */
  useEffect(() => {
    const added = consoleCount - seen.current;
    seen.current = consoleCount;
    // 满载或 reset 后，快照只包含仍可回放的尾部。
    const fresh = storeLines.slice(Math.max(0, storeLines.length - added));
    if (fresh.length) setLines((prev) => appendLines(prev, fresh));
  }, [consoleCount, storeLines]);

  /** OptionsDialog.cs:161 logView.ScrollToEnd() */
  useLayoutEffect(() => {
    const element = log.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [lines]);

  /**
   * OptionsDialog.cs:167-168 —— /help 本地开帮助；有会话才发 console 动作。
   * 判据是「会话在」而不是「帧循环连上了」：session.send 在没有 sid 时只排队不报错，
   * 用 connected 会把命令悄悄吞掉（审计 #06 严重 9）。
   */
  const submit = () => {
    const raw = input.trim();
    const command = new Map([
      ["/unlock-abathur", "/abathur-lab"], ["/unlock-stukov", "/stukov-experiments"],
      ["/unlock-dehaka", "/dehaka-primal"],
    ]).get(raw) ?? raw;
    if (!command) return;
    setInput("");
    setLines((prev) => appendLines(prev, ["> " + command]));
    if (command.startsWith("/unlock-")) {
      const name = new Map([["raynor", "雷诺"], ["kerrigan", "凯瑞甘"], ["artanis", "阿塔尼斯"], ["mengsk", "蒙斯克"]]).get(command.slice(8));
      void api.unlockMain(command).then(() => {
        window.dispatchEvent(new Event("spire-main-unlocked"));
        setLines((prev) => appendLines(prev, [name + "已解锁。"]));
      }).catch((error: unknown) => {
        setLines((prev) => appendLines(prev, [error instanceof Error ? error.message : "无法解锁指挥官。"]));
      });
      return;
    }
    if (command === "/help") {
      openCommandHelp();
      return;
    }
    if (command === "/abathur-lab") {
      void api.saveAbathur({ code: command }).then(({ plan }) => {
        window.dispatchEvent(new CustomEvent("spire-abathur-unlocked", { detail: plan }));
        setLines((prev) => appendLines(prev, ["阿巴瑟已解锁。使用阿巴瑟开始旅程，在星图底栏打开生物编辑器。"]));
      }).catch((error: unknown) => {
        setLines((prev) => appendLines(prev, [error instanceof Error ? error.message : "无法解锁阿巴瑟。"]));
      });
      return;
    }
    if (command === "/dehaka-primal") {
      void api.unlockDehakaLab(command).then(() => {
        window.dispatchEvent(new Event("spire-dehaka-unlocked"));
        setLines((prev) => appendLines(prev, ["德哈卡实验版已解锁。可在指挥官页面新建旅程。"]));
      }).catch((error: unknown) => {
        setLines((prev) => appendLines(prev, [error instanceof Error ? error.message : "无法解锁德哈卡。"]));
      });
      return;
    }
    if (command === "/stukov-experiments") {
      void api.unlockStukovLab(command).then(() => {
        window.dispatchEvent(new Event("spire-stukov-unlocked"));
        setLines((prev) => appendLines(prev, ["斯托科夫实验版已解锁。可在指挥官页面新建旅程。"]));
      }).catch((error: unknown) => {
        setLines((prev) => appendLines(prev, [error instanceof Error ? error.message : "无法解锁斯托科夫。"]));
      });
      return;
    }
    const status = session.status;
    if (status === "live" || status === "fixtures") session.send({ action: "console", text: command });
    else setLines((prev) => appendLines(prev, ["读取或开始旅程后可执行战役命令。"]));
  };

  return (
    <div className={s.body}>
      <div className={s.root} data-screen="console">
      <div className={s.log} ref={log} role="log" aria-live="polite">
        {lines.join("\n")}
      </div>
      <div className={s.bottom}>
        <Input
          ref={field}
          value={input}
          placeholder="输入命令，/help 查看全部"
          onValueChange={(next: string) => setInput(next)}
          onKeyDown={(event: ReactKeyboardEvent<HTMLInputElement>) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            submit();
          }}
        />
        {/* OptionsDialog.cs:15 ActionButton：Height 34 */}
        <HudButton tone="hero" block={false} style={{ ["--_h" as string]: "34px" }} onClick={submit}>
          发送
        </HudButton>
      </div>
    </div>
    </div>
  );
}

let consoleId: string | null = null;

const isOpen = (id: string | null) => !!id && overlay.getSnapshot().stack.some((entry) => entry.id === id);

/** OptionsDialog.cs:163-165 —— 打开与关闭是同一个入口（再点一次关窗）。 */
export function openConsole(): void {
  if (isOpen(consoleId)) {
    overlay.close(consoleId ?? undefined);
    return;
  }
  consoleId = overlay.push({
    title: "控制台与运行日志",
    width: 820,
    height: 520,
    render: (handle) => <ConsoleBody handle={handle} />,
  });
}

/**
 * PORT-CONTRACT §8.1 把 /session/:run/console 登记成屏幕路由，而基线里它是浮窗。
 * 路由挂上时弹出浮窗，再把路由换回星图 —— 主视图就留在浮窗下面，和 OverlayPanel 的层次一致。
 */
export default function ConsoleScreen() {
  const navigate = useNavigate();
  const opened = useRef(false);
  useEffect(() => {
    // StrictMode 会把 effect 跑两遍，而 openConsole 是开关：第二遍会把刚开的窗又关掉
    if (opened.current) return;
    opened.current = true;
    openConsole();
    const run = /^\/session\/([^/]+)/.exec(window.location.pathname)?.[1];
    navigate(run ? `/session/${run}/route` : "/home", { replace: true });
  }, [navigate]);
  return null;
}
