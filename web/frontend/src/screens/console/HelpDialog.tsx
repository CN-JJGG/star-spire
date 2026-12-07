import { useEffect, useRef, useState } from "react";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Empty } from "../../ui/blocks";
import { t } from "../../i18n";
import { HELP_HEAD, helpBlocks, helpHeaderVisible } from "./help";
import "./console.css";

/**
 * 命令帮助弹窗 —— slay_console.open_help()（:70-94）。
 * 弹窗本体照 Kivy Popup（kivy/data/style.kv:526-556）：12dp 内边距、标题 14sp、
 * 标题下 4dp 槽里居中一条 2dp 分隔线、内容区 padding 16 / spacing 12。
 * 内容照 :76-94：搜索框 34、说明 13、关闭按钮 34、尺寸 min(1000, 90%宽) × min(720, 90%高)。
 * 说明正文是 get_help_text()（:52-65）的平铺块，Kivy 没有分组 —— 这里同样不分。
 */
export function HelpDialog({ onClose }: { onClose: () => void }) {
  const [query, setQuery] = useState("");
  const commands = useSession().consoleCommands;
  const blocks = helpBlocks(query, commands);
  const bodyRef = useRef<HTMLDivElement>(null);

  // 命令表由后端现取（Kivy 打开弹窗时同样是调 get_help_text()）；空文本 = 只要表，不进日志。
  useEffect(() => { send({ action: "console", text: "" }); }, []);

  // filter_help 里 scroll.scroll_y = 1（:90）：换关键词后回到顶部。
  useEffect(() => { if (bodyRef.current) bodyRef.current.scrollTop = 0; }, [query]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="console__overlay" onClick={onClose}>
      <div
        className="console__help sc2-panel"
        role="dialog"
        aria-modal="true"
        aria-label={t("console.help.title")}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="console__helpTitle">{t("console.help.title")}</h2>
        <div className="console__helpSep" aria-hidden="true" />
        <div className="console__helpRoot">
          <input
            className="console__helpSearch"
            aria-label={t("console.help.search")}
            autoFocus
            value={query}
            placeholder={t("console.help.searchPlaceholder")}
            onChange={(event) => setQuery(event.target.value)}
          />
          <div className="console__helpBody" ref={bodyRef}>
            {helpHeaderVisible(query) ? (
              <>
                <p className="console__helpHead">{t(HELP_HEAD[0])}</p>
                <p className="console__helpIntro">{t(HELP_HEAD[1])}</p>
              </>
            ) : null}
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
          <Button className="console__helpClose" onClick={onClose}>
            {t("console.help.close")}
          </Button>
        </div>
      </div>
    </div>
  );
}
