import { useEffect, useState } from "react";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Empty, SearchField } from "../../ui/blocks";
import { t } from "../../i18n";
import { HELP_HEAD, helpBlocks } from "./help";
import "./console.css";

/**
 * 命令帮助弹窗 —— slay_console.open_help()。
 * 照抄：弹窗 min(1000, 90%宽) × min(720, 90%高)、内边距 16、间距 12、
 * 搜索框 34、关闭按钮 34、说明字号 13、标题「命令帮助 · /help」。
 * 不等价：Kivy 是一个 Popup（自绘背景、可拖动），这里用遮罩层 + CSS 面板。
 */
export function HelpDialog({ onClose }: { onClose: () => void }) {
  const [query, setQuery] = useState("");
  const commands = useSession().consoleCommands;
  const blocks = helpBlocks(query, commands);

  // 命令表由后端现取（Kivy 打开弹窗时同样是调 get_help_text()）；空文本 = 只要表，不进日志。
  useEffect(() => { send({ action: "console", text: "" }); }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="console__overlay" onClick={onClose}>
      <div
        className="console__help panel"
        role="dialog"
        aria-label={t("console.help.title")}
        onClick={(e) => e.stopPropagation()}
      >
        <SearchField
          className="console__helpSearch"
          ariaLabel={t("console.help.search")}
          autoFocus
          value={query}
          placeholder={t("console.help.searchPlaceholder")}
          onChange={setQuery}
        />
        <div className="console__helpBody">
          <p className="console__helpHead">{t(HELP_HEAD[0])}</p>
          <p className="console__helpIntro">{t(HELP_HEAD[1])}</p>
          {blocks.map((b) => (
            <div key={b.command} className="console__helpItem">
              <div className="console__helpCmd">
                /{b.command}
                {b.signature ? <span className="console__helpArgs">{b.signature}</span> : null}
              </div>
              <div className="console__helpText">{b.text}</div>
            </div>
          ))}
          {blocks.length === 0 ? <Empty text={t("console.help.empty")} /> : null}
        </div>
        <Button className="console__helpClose" onClick={onClose}>{t("console.help.close")}</Button>
      </div>
    </div>
  );
}
