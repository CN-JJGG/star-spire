import { useEffect, useRef, useState } from "react";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Field } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { HelpDialog } from "./HelpDialog";
import "./console.css";

/**
 * 控制台 —— 移植 slay_console.attach_console() + key_name() 的 F10 热键。
 * 照抄：标题「控制台与运行日志」字号 17、标题行高 36 / 间距 12、
 * 「命令帮助」按钮宽 130、页内边距 12 / 间距 8、输入提示
 * 「输入命令 · /help 查看全部说明」；日志是后端 console 帧逐行推送（store.consoleLines）。
 * 不等价：Kivy 把日志控件塞进客户端页签、输入框是客户端全局 TextInput，F10 切换整个页签；
 * 这里开关只由外壳（App 的 F10）持有 —— 与 Kivy 的 toggle() 一样只有一个开关
 * （slay_console.py:123），本组件不再自持第二个 open 状态。
 */
export function Console({ onCollapse }: { onCollapse: () => void }) {
  useLang(); // 订阅语言：setLang 之后本屏重渲染（日志行是后端帧，不进词条表）。
  const lines = useSession().consoleLines;
  const [draft, setDraft] = useState("");
  // ?panel=console&help=1 直接开帮助（截图/联调用，仍只有这一个开关）。
  const [help, setHelp] = useState(() => new URLSearchParams(location.search).get("help") === "1");
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lines.length]);

  const submit = () => {
    const text = draft.trim();
    if (!text) return;
    send({ action: "console", text });
    setDraft("");
  };

  return (
    <div className="console">
      <div className="console__header">
        <h1 className="console__title">{t("console.title")}</h1>
        <Button className="console__helpBtn" onClick={() => setHelp(true)}>{t("console.helpButton")}</Button>
        <Button className="console__collapse" onClick={onCollapse}>{t("console.collapse")}</Button>
      </div>

      <div className="console__log" ref={logRef}>
        {lines.map((line, i) => (
          <div key={i} className="console__line">{line}</div>
        ))}
        {lines.length === 0 ? <div className="console__empty">{t("console.empty")}</div> : null}
      </div>

      <Field
        className="console__input"
        ariaLabel={t("console.inputLabel")}
        value={draft}
        placeholder={t("console.inputPlaceholder")}
        onChange={setDraft}
        onKeyDown={(event) => { if (event.key === "Enter") submit(); }}
      />

      {help ? <HelpDialog onClose={() => setHelp(false)} /> : null}
    </div>
  );
}
