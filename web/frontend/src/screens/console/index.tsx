import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { t, useLang } from "../../i18n";
import { Button } from "../../ui/Button";
import { HelpDialog } from "./HelpDialog";
import "./console.css";

/**
 * 控制台 —— slay_console.attach_console()（:106-121）。
 * 版式逐条照 Kivy：panel(page, border=False) + 内边距 12 / 间距 8、标题行 36 / 间距 12、
 * 标题 17 且取 accent（themed_text(title, True)）、「命令帮助」按钮宽 130、
 * 输入条 40 高（slay_theme.py:613-615）、hint_text 原文（:121）。
 * 输入历史：kvui.py:696-740 的 CommandPromptTextInput —— 只记 / 与 ! 开头的命令，最多 50 条，
 * ↑ 往更早、↓ 往更近，越过最近一条再按 ↓ 清空。
 * 不等价：Kivy 把日志页签与客户端全局 TextInput 拼在一起、F10 是 Window 级热键（:131-136）；
 * 这里开关只由外壳（App 的 F10）持有，本组件不再自持第二个 open 状态。
 */
const HISTORY_LIMIT = 50;
/** kvui.py:692-693 is_command_input()：首字符是 / 或 !。 */
const isCommand = (text: string) => text.length > 0 && "/!".includes(text[0]);

export function Console({ onCollapse }: { onCollapse: () => void }) {
  useLang(); // 订阅语言：setLang 之后本屏重渲染（日志行是后端帧，不进词条表）。
  const lines = useSession().consoleLines;
  const [draft, setDraft] = useState("");
  // ?panel=console&help=1 直接开帮助（截图/联调用，仍只有这一个开关）。
  const [help, setHelp] = useState(() => new URLSearchParams(location.search).get("help") === "1");
  const logRef = useRef<HTMLDivElement>(null);
  const history = useRef<string[]>([]);
  const cursor = useRef(-1);

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lines.length]);

  const submit = () => {
    const text = draft.trim();
    if (!text) return;
    send({ action: "console", text });
    if (isCommand(text)) history.current = [text, ...history.current].slice(0, HISTORY_LIMIT);
    cursor.current = -1;
    setDraft("");
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") { submit(); return; }
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    const next = cursor.current + (event.key === "ArrowUp" ? 1 : -1);
    if (next < -1 || next >= history.current.length) return; // kvui.py:731-740：越界不动，-1 清空
    event.preventDefault();
    cursor.current = next;
    setDraft(next === -1 ? "" : history.current[next]);
  };

  return (
    <>
      <div className="console sc2-panel">
        <div className="console__header">
          <h1 className="console__title">{t("console.title")}</h1>
          <Button className="console__helpBtn" onClick={() => setHelp(true)}>
            {t("console.helpButton")}
          </Button>
          <Button className="console__collapse" onClick={onCollapse}>
            {t("console.collapse")}
          </Button>
        </div>

        <div className="console__log" ref={logRef}>
          {lines.map((line, i) => (
            <div key={i} className="console__line">{line}</div>
          ))}
          {lines.length === 0 ? <div className="console__empty">{t("console.empty")}</div> : null}
        </div>

        <div className="console__bar">
          <input
            className="sc2-field console__input"
            aria-label={t("console.inputLabel")}
            autoFocus
            value={draft}
            placeholder={t("console.inputPlaceholder")}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
        </div>
      </div>

      {help ? <HelpDialog onClose={() => setHelp(false)} /> : null}
    </>
  );
}
