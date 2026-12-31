import { makeStyles } from "@fluentui/react-components";
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../session/http";
import { useSession } from "../../session/client";
import { useFrames } from "../../session/store";
import { HudButton } from "../../ui";
import { Input } from "../../ui/monohud";
import { overlay, type OverlayHandle } from "../../ui/overlay";
import { gesture, isEditableTarget, useDisplay } from "../settings/display";
import {
  commandInfo,
  commandMatches,
  commonPrefix,
  cycleCompletion,
  tokenizeUsage,
  type CompletionState,
  type ConsoleCommand,
} from "./commands";
import { openCommandHelp } from "./help";

/**
 * OptionsDialog.cs:157-174 —— 控制台与运行日志。
 * 基线是叠在主视图上的 ToolWindow("控制台与运行日志",820,520)（OverlayPanel.cs:26-35），不是整屏路由，
 * 所以这里只有 openConsole()：标题 / 面板皮肤 / 17px 内边距都由 OverlayFrame 出（BridgeWindow.xaml:49）。
 * /session/:run/console 仍登记在 PORT-CONTRACT；路由挂上时把浮窗弹出来再把主视图还回去（见下方默认导出）。
 */

/** OptionsDialog.cs:160 —— 日志最多留 650 行 */
const MAX_LINES = 650;

/**
 * 需要开发者口令的命令 → 它解锁的 scope（后端 app.py 的 CONSOLE_COMMANDS 同名同值）。
 * 口令由后端校验，前端既不存也不判。其余命令（/credits、/victory、/godmode、/boon、/addtest……）
 * 是作弊命令，照旧直发 session。
 */
const PROTECTED = new Map<string, string>([
  ["/unlock-kerrigan", "commander:kerrigan"],
  ["/unlock-artanis", "commander:artanis"],
  ["/unlock-mengsk", "commander:mengsk"],
  ["/abathur-lab", "experiment:abathur"],
  ["/unlock-abathur", "experiment:abathur"],
  ["/dehaka-primal", "experiment:dehaka"],
  ["/unlock-dehaka", "experiment:dehaka"],
  ["/stukov-experiments", "experiment:stukov"],
  ["/unlock-stukov", "experiment:stukov"],
]);

/** 命令别名归一：/unlock-abathur → /abathur-lab 等（基线里两条写法等价，两边都在白名单里）。 */
const ALIASES = new Map([
  ["/unlock-abathur", "/abathur-lab"],
  ["/unlock-stukov", "/stukov-experiments"],
  ["/unlock-dehaka", "/dehaka-primal"],
]);

/** 实验版解锁成功后通知选角页刷新的事件（主线指挥官走下面 unlockEvent 的 commander: 分支）。 */
const UNLOCK_EVENTS = new Map<string, () => Event>([
  ["experiment:abathur", () => new CustomEvent("spire-abathur-unlocked", { detail: null })],
  ["experiment:dehaka", () => new Event("spire-dehaka-unlocked")],
  ["experiment:stukov", () => new Event("spire-stukov-unlocked")],
]);

/** scope → 该发的事件：commander:<id> 都是主线解锁，实验版按 scope 各发一条。 */
const unlockEvent = (scope: string | undefined): (() => Event) | undefined =>
  !scope ? undefined
    : scope.startsWith("commander:") ? () => new Event("spire-main-unlocked")
      : UNLOCK_EVENTS.get(scope);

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
  /** 开发者口令面板：贴在底栏下面，皮肤与日志区同一套令牌，不引入新的颜色 */
  auth: {
    display: "flex",
    flexDirection: "column",
    gap: "6px",
    marginTop: "7px",
    padding: "8px 9px",
    background: "var(--ss-input-bg)",
    color: "var(--ss-input-fg)",
    border: "1px solid var(--ss-input-border)",
  },
  authHint: { color: "var(--ss-caption-fg)" },
  authRow: { display: "flex", alignItems: "center", gap: "8px" },
  /** monohud Input 默认撑满整行；套层 flex:1 限宽，右侧的确认/取消才不会被挤出面板。 */
  authField: { flex: 1, minWidth: 0 },
  /** 输入行与候选浮层的定位容器：候选窗绝对定位在输入框上方，不挤压日志、不裁切列表。 */
  commandDock: { position: "relative", flexShrink: 0 },
  /** 命令候选窗：参考 Minecraft 命令补全，浮在输入行上方，带行内预览、候选高亮与用法提示。 */
  suggestPanel: {
    position: "absolute",
    left: 0,
    right: 0,
    bottom: "calc(100% + 6px)",
    zIndex: 3,
    display: "flex",
    flexDirection: "column",
    gap: "6px",
    maxHeight: "292px",
    boxSizing: "border-box",
    padding: "8px 10px",
    background: "var(--ss-overlay-bg)",
    color: "var(--ss-input-fg)",
    border: "1px solid var(--ss-input-border)",
    overflow: "hidden",
  },
  previewRow: {
    display: "flex",
    alignItems: "baseline",
    gap: 0,
    minWidth: 0,
    minHeight: "18px",
    fontFamily: "var(--ss-font-code)",
    fontSize: "var(--ss-type-body)",
    whiteSpace: "nowrap",
    overflow: "hidden",
  },
  previewTyped: { color: "var(--ss-faction-accent)" },
  previewGhost: { color: "var(--ss-caption-fg)", opacity: 0.55 },
  previewMode: {
    marginLeft: "auto",
    flexShrink: 0,
    color: "var(--ss-quiet-fg)",
    fontSize: "var(--ss-type-micro)",
    fontFamily: "var(--ss-font)",
  },
  suggestList: {
    display: "flex",
    flexDirection: "column",
    gap: "1px",
    minHeight: 0,
    maxHeight: "186px",
    overflowY: "auto",
    paddingRight: "2px",
  },
  suggestRow: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    minHeight: "25px",
    boxSizing: "border-box",
    padding: "2px 8px",
    cursor: "pointer",
    color: "var(--ss-caption-fg)",
    fontFamily: "var(--ss-font-code)",
    fontSize: "var(--ss-type-detail)",
    whiteSpace: "nowrap",
    overflow: "hidden",
  },
  suggestRowActive: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    minHeight: "25px",
    boxSizing: "border-box",
    padding: "2px 8px",
    cursor: "pointer",
    color: "var(--ss-input-fg)",
    background: "var(--ss-sector-bg-selected)",
    boxShadow: "inset 2px 0 0 var(--ss-faction-accent)",
    fontFamily: "var(--ss-font-code)",
    fontSize: "var(--ss-type-detail)",
    whiteSpace: "nowrap",
    overflow: "hidden",
  },
  rowName: { display: "inline-flex", alignItems: "baseline", minWidth: 0, whiteSpace: "nowrap" },
  matchText: { color: "var(--ss-faction-accent)" },
  restText: { color: "var(--ss-caption-fg)", opacity: 0.72 },
  usageBox: {
    display: "flex",
    flexDirection: "column",
    gap: "2px",
    minHeight: 0,
    paddingTop: "6px",
    borderTop: "1px solid var(--ss-input-border)",
  },
  usageLine: {
    display: "flex",
    alignItems: "baseline",
    flexWrap: "wrap",
    gap: "6px",
    fontSize: "var(--ss-type-compact)",
  },
  usageLabel: { color: "var(--ss-caption-fg)", fontSize: "var(--ss-type-micro)" },
  usageCommand: { color: "var(--ss-faction-accent)", fontFamily: "var(--ss-font-code)" },
  usageArgument: { color: "var(--ss-input-fg)", fontFamily: "var(--ss-font-code)" },
  usageOptional: { color: "var(--ss-credit-fg)", fontFamily: "var(--ss-font-code)" },
  usageDesc: {
    color: "var(--ss-caption-fg)",
    fontSize: "var(--ss-type-micro)",
    whiteSpace: "nowrap",
    overflow: "hidden",
    textOverflow: "ellipsis",
  },
});

function ConsoleBody({ handle }: { handle: OverlayHandle }) {
  const s = useStyles();
  const session = useSession();
  const { console: storeLines, consoleCount } = useFrames();
  const [lines, setLines] = useState<string[]>([]);
  const [input, setInput] = useState("");
  /** Tab 循环补全的候选集；手动改输入时清空，重新按当前前缀匹配。 */
  const [completion, setCompletion] = useState<CompletionState | null>(null);
  /** 方向键/鼠标悬停选中的候选下标（prefix 阶段）；循环补全时以 completion.index 为准。 */
  const [selected, setSelected] = useState(0);
  /** Escape 关闭候选窗但不关控制台；输入再次变化时恢复候选。 */
  const [dismissed, setDismissed] = useState(false);
  /** 等口令的受保护命令；非空时底栏下面挂权限面板，不执行、也不发 session。 */
  const [pending, setPending] = useState<string | null>(null);
  /** 口令只活在这一屏的内存里：不回显、不进日志、请求一结束立刻清空。 */
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const hotkey = useDisplay().keys.console_hotkey;
  const seen = useRef(0);
  const log = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const auth = useRef<HTMLInputElement>(null);
  const suggestList = useRef<HTMLDivElement>(null);
  /** 提交锁：state 是异步更新的，连按两次 Enter 要靠它挡住重复提交。 */
  const inFlight = useRef(false);
  /** 浮窗句柄每次渲染都是新对象：挂进 ref，键监听才不用反复解绑。 */
  const close = useRef(handle);
  close.current = handle;

  /** 当前前缀的候选；循环补全阶段保留原始候选列表并用 completion.index 选中。 */
  const matches = commandMatches(input);
  const cycling = completion && completion.names[completion.index] === input ? completion : null;
  const candidates: ConsoleCommand[] = cycling
    ? cycling.names
        .map((name) => commandInfo(name))
        .filter((command): command is ConsoleCommand => Boolean(command))
    : matches;
  const activeIndex = cycling ? cycling.index : Math.min(selected, Math.max(0, candidates.length - 1));
  const activeCommand = candidates[activeIndex];
  const suggestionsOpen = !pending && !dismissed && candidates.length > 0 && activeCommand !== undefined;

  const acceptSuggestion = (index: number) => {
    const command = candidates[index];
    if (!command) return;
    setInput(command.name);
    setCompletion({ names: candidates.map((item) => item.name), index });
    setSelected(index);
    setDismissed(false);
  };

  /** 方向键 / PageUp / PageDown / 滚轮移动选择；循环补全时同步把选中项写进输入框。 */
  const moveSuggestion = (delta: number) => {
    if (!suggestionsOpen || candidates.length === 0) return;
    if (cycling) {
      const nextIndex = (cycling.index + delta + candidates.length) % candidates.length;
      setInput(candidates[nextIndex].name);
      setCompletion({ names: cycling.names, index: nextIndex });
      setSelected(nextIndex);
      return;
    }
    setSelected((activeIndex + delta + candidates.length) % candidates.length);
  };

  const hoverSuggestion = (index: number) => {
    if (!suggestionsOpen || index === activeIndex) return;
    if (cycling) {
      const command = candidates[index];
      if (!command) return;
      setInput(command.name);
      setCompletion({ names: cycling.names, index });
      setSelected(index);
      return;
    }
    setSelected(index);
  };

  /**
   * OptionsDialog.cs:173 input.Focus() —— 打开时聚焦命令输入框；
   * 权限面板一开焦点交给口令框，面板关掉后还给命令输入框。
   */
  useEffect(() => {
    if (pending) auth.current?.focus();
    else field.current?.focus();
  }, [pending]);

  /**
   * 权限面板开着时 Esc 只关面板：浮窗栈的 Esc 监听挂在 document 捕获阶段，
   * 这里在 window 捕获阶段先一步吃掉这次按键，控制台本身（和它的快捷键）不受影响。
   * 提交中同样要吃掉这次按键（口令已经发出去了，等结果落地），但不能把控制台一起关掉。
   */
  useEffect(() => {
    if (!pending) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) return;
      event.preventDefault();
      event.stopPropagation();
      if (inFlight.current) return;
      setPassword("");
      setPending(null);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [pending]);

  /**
   * 候选窗开着时，第一次 Esc 只收起候选窗（Minecraft 命令补全行为），
   * 不关闭控制台；再次按 Esc 才交给浮窗栈关窗。window 捕获阶段先于浮窗栈的 document 监听。
   */
  useEffect(() => {
    if (!suggestionsOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.isComposing) return;
      event.preventDefault();
      event.stopPropagation();
      setDismissed(true);
      setCompletion(null);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [suggestionsOpen]);

  /** 选中行保持可见（Minecraft 候选列表的选中项滚动到可视区域）。 */
  useEffect(() => {
    if (!suggestionsOpen) return;
    const row = suggestList.current?.querySelector('[aria-selected="true"]') as HTMLElement | null;
    row?.scrollIntoView?.({ block: "nearest" });
  }, [suggestionsOpen, activeIndex, input, completion]);

  /** 鼠标滚轮在候选列表里移动选择（不滚动整个日志）。 */
  useEffect(() => {
    if (!suggestionsOpen) return;
    const list = suggestList.current;
    if (!list) return;
    const onWheel = (event: WheelEvent) => {
      if (event.deltaY === 0) return;
      event.preventDefault();
      moveSuggestion(event.deltaY > 0 ? 1 : -1);
    };
    list.addEventListener("wheel", onWheel, { passive: false });
    return () => list.removeEventListener("wheel", onWheel);
  });

  /** OptionsDialog.cs:172 —— Esc（浮窗栈负责，OverlayPanel.cs:61-66）或控制台快捷键关窗。 */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.repeat || event.metaKey ||
          overlay.getSnapshot().stack.at(-1)?.id !== consoleId ||
          event.key === "Escape") return;
      if (gesture(event) !== hotkey) return;
      // `~` 是可打印字符：焦点在输入框里时让它正常输入，不关窗；其他位置才作为热键。
      if (isEditableTarget(event.target)) return;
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
   *
   * 受保护的开发者命令（PROTECTED）不在这里执行：先进权限面板要口令，
   * 确认后走 POST /api/console/command（见 confirmAuth），其余命令照旧直发 session。
   */
  const submit = () => {
    const raw = input.trim();
    const command = ALIASES.get(raw) ?? raw;
    if (!command) return;
    setInput("");
    setCompletion(null);
    setSelected(0);
    setDismissed(false);
    if (command === "/unlock-raynor") {
      // 雷诺始终默认解锁，不占用开发者口令，也不发给运行时。
      setLines((prev) => appendLines(prev, ["> " + command, "雷诺已默认解锁，无需解锁命令。"]));
      return;
    }
    if (PROTECTED.has(command)) {
      setPassword("");
      setPending(command);
      return;
    }
    setLines((prev) => appendLines(prev, ["> " + command]));
    if (command === "/help") {
      openCommandHelp();
      return;
    }
    const status = session.status;
    if (status === "live" || status === "fixtures") session.send({ action: "console", text: command });
    else setLines((prev) => appendLines(prev, ["读取或开始旅程后可执行战役命令。"]));
  };

  /** 取消口令输入：面板收起，口令立刻丢掉，命令不执行。 */
  const cancelAuth = () => {
    if (inFlight.current) return;
    setPassword("");
    setPending(null);
  };

  /**
   * 确认口令 —— 唯一一处把口令发出去的地方。口令只作为这次请求的参数存在：
   * 不进日志、不进历史，请求一结束（成功或失败）立刻从 state 里清掉并收起面板。
   * 成功时回显服务端给的 message，并按 scope 通知选角页刷新解锁状态。
   */
  const confirmAuth = () => {
    if (!pending || inFlight.current) return;
    const command = pending;
    const secret = password;
    inFlight.current = true;
    setSubmitting(true);
    setLines((prev) => appendLines(prev, ["> " + command]));
    void api.consoleCommand(command, secret).then((result) => {
      setLines((prev) => appendLines(prev, [result.message]));
      if (!result.ok) return;
      // scope 由后端给；认不出来时按命令自己登记的 scope 兜底。
      const notify = unlockEvent(result.scope) ?? unlockEvent(PROTECTED.get(command));
      if (notify) window.dispatchEvent(notify());
    }).catch((error: unknown) => {
      // 后端 403 的正文就是「口令无效或无权执行该命令。」；口令本身绝不回显。
      setLines((prev) => appendLines(prev, [error instanceof Error ? error.message : "口令无效或无权执行该命令。"]));
    }).finally(() => {
      inFlight.current = false;
      setSubmitting(false);
      setPassword("");
      setPending(null);
    });
  };

  const previewPrefix = activeCommand ? commonPrefix(input, activeCommand.name) : "";
  const previewGhost = activeCommand ? activeCommand.name.slice(previewPrefix.length) : "";

  return (
    <div className={s.body}>
      <div className={s.root} data-screen="console">
      <div className={s.log} ref={log} role="log" aria-live="polite">
        {lines.join("\n")}
      </div>
      <div className={s.commandDock}>
      {suggestionsOpen && activeCommand && (
        <div className={s.suggestPanel} role="group" aria-label="命令补全">
          <div className={s.previewRow} aria-label="命令预览">
            <span className={s.previewTyped}>{previewPrefix}</span>
            <span className={s.previewGhost}>{previewGhost}</span>
            <span className={s.previewMode}>{cycling ? "Tab 切换 · ↑↓ 选择" : "Tab 补全 · ↑↓ 选择"}</span>
          </div>
          <div className={s.suggestList} ref={suggestList} role="listbox" aria-label="命令候选">
            {candidates.map((command, index) => {
              const matched = commonPrefix(input, command.name);
              return (
                <div
                  key={command.name}
                  role="option"
                  aria-selected={index === activeIndex}
                  className={index === activeIndex ? s.suggestRowActive : s.suggestRow}
                  onMouseDown={(event) => event.preventDefault()}
                  onMouseEnter={() => hoverSuggestion(index)}
                  onClick={() => acceptSuggestion(index)}
                >
                  <span className={s.rowName}>
                    <span className={s.matchText}>{matched}</span>
                    <span className={s.restText}>{command.name.slice(matched.length)}</span>
                  </span>
                </div>
              );
            })}
          </div>
          <div className={s.usageBox}>
            <div className={s.usageLine}>
              <span className={s.usageLabel}>用法</span>
              {tokenizeUsage(activeCommand.usage).map((token, index) => (
                <span
                  key={`${token.text}-${index}`}
                  className={
                    token.tone === "command"
                      ? s.usageCommand
                      : token.tone === "optional"
                        ? s.usageOptional
                        : s.usageArgument
                  }
                >
                  {token.text}
                </span>
              ))}
            </div>
            <div className={s.usageDesc}>{activeCommand.description}</div>
          </div>
        </div>
      )}
      <div className={s.bottom}>
        <Input
          ref={field}
          value={input}
          placeholder="输入命令，/help 查看全部"
          onValueChange={(next: string) => {
            setInput(next);
            setCompletion(null);
            setSelected(0);
            setDismissed(false);
          }}
          onKeyDown={(event: ReactKeyboardEvent<HTMLInputElement>) => {
            const composing = event.nativeEvent?.isComposing ?? false;
            if (!composing && suggestionsOpen) {
              if (event.key === "Tab") {
                event.preventDefault();
                if (cycling) {
                  const next = cycleCompletion(input, completion, event.shiftKey);
                  if (next) {
                    setInput(next.value);
                    setCompletion(next.state);
                    setSelected(next.state.index);
                  }
                  return;
                }
                const index = event.shiftKey
                  ? (activeIndex - 1 + candidates.length) % candidates.length
                  : activeIndex;
                acceptSuggestion(index);
                return;
              }
              if (event.key === "ArrowDown" || event.key === "ArrowUp" ||
                  event.key === "PageDown" || event.key === "PageUp") {
                event.preventDefault();
                const step = event.key === "ArrowDown" ? 1
                  : event.key === "ArrowUp" ? -1
                    : event.key === "PageDown" ? 5 : -5;
                moveSuggestion(step);
                return;
              }
              if (event.key === "Enter" && activeCommand && activeCommand.name !== input) {
                event.preventDefault();
                acceptSuggestion(activeIndex);
                return;
              }
            }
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
      {/* 开发者权限：口令框是 password 类型，输入内容不回显、不进日志；面板排在底栏之后，命令输入框仍是第一个 input */}
      {pending && (
        <div className={s.auth} role="group" aria-label="开发者权限">
          <div className={s.authHint}>该命令需要开发者权限：{pending}</div>
          <div className={s.authRow}>
            <div className={s.authField}>
              <Input
                ref={auth}
                type="password"
                autoComplete="off"
                aria-label="开发者口令"
                value={password}
                placeholder="输入开发者口令"
                onValueChange={(next: string) => setPassword(next)}
                onKeyDown={(event: ReactKeyboardEvent<HTMLInputElement>) => {
                  if (event.key !== "Enter") return;
                  event.preventDefault();
                  confirmAuth();
                }}
              />
            </div>
            <HudButton
              tone="hero"
              block={false}
              disabled={submitting || password.length === 0}
              style={{ ["--_h" as string]: "34px" }}
              onClick={confirmAuth}
            >
              确认
            </HudButton>
            <HudButton block={false} disabled={submitting} style={{ ["--_h" as string]: "34px" }} onClick={cancelAuth}>
              取消
            </HudButton>
          </div>
        </div>
      )}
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
