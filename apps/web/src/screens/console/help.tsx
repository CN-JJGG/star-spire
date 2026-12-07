import { Input, makeStyles } from "@fluentui/react-components";
import { useEffect, useState } from "react";
import { GameTooltip } from "../../ui";
import { showNotice } from "../../ui/notify";
import { overlay } from "../../ui/overlay";

/**
 * OptionsDialog.cs:175-182 —— 控制台命令帮助（浮窗 680×510，正文来自 Theme/command-help.txt）。
 * 内容是 DockPanel Margin 12：搜索框 Dock=Top、正文填满剩余，DockPanel 默认没有间距。
 * 正文是普通只读 TextBox：不加字体、不加行高、纵向滚动条隐藏（:179）。
 */

/** 相对 public/ 的路径；scripts/sync-assets.py 把 Desktop/Theme 同步到 public/theme。 */
export const COMMAND_HELP_PATH = "/theme/command-help.txt";

const useStyles = makeStyles({
  /** OptionsDialog.cs:177 var dock = new DockPanel{ Margin = new Thickness(12) } */
  root: { display: "flex", flexDirection: "column", flex: 1, minHeight: 0, gap: "0", padding: "12px" },
  /** 浮窗的 body 是 auto 高度的弹性盒：不给它定高，下面 flex:1 的那块只会让出标题那一点 */
  /** 同上：浮窗 510（OptionsDialog.cs:176），视口反推 36 + 13 + 34 */
  surface: { display: "flex", flexDirection: "column", height: "calc(min(100vh - 36px, 510px) - 72px)", minHeight: 0 },
  /**
   * OptionsDialog.cs:177 search Height 32。
   * Fluent 的 Input 自带一层 contentBefore / contentAfter 按钮；WPF 的 TextBox 没有，去掉并让输入框吃满 32px。
   */
  search: {
    position: "relative",
    width: "100%",
    height: "32px",
    flex: "none",
    "& [slot='contentBefore'], & [slot='contentAfter']": { display: "none" },
    "& input": { height: "32px", padding: "0 9px" },
  },
  /** OptionsDialog.cs:179 body：只读、换行、纵滚动条隐藏 */
  body: {
    flex: 1,
    minHeight: 0,
    overflowY: "auto",
    overflowX: "hidden",
    whiteSpace: "pre-wrap",
    background: "var(--ss-input-bg)",
    color: "var(--ss-input-fg)",
    border: "1px solid var(--ss-input-border)",
    padding: "6px 9px",
    scrollbarWidth: "none",
    "::-webkit-scrollbar": { display: "none" },
  },
});

/** OptionsDialog.cs:178-180 —— ReplaceLineEndings("\n").Split("\n\n", RemoveEmptyEntries) */
export function splitCommandHelp(text: string): string[] {
  return text
    .replace(/\r\n?/g, "\n")
    .split("\n\n")
    .filter((block) => block.length > 0);
}

/** OptionsDialog.cs:180 —— 大小写无关的子串过滤 */
export function filterCommandHelp(blocks: string[], query: string): string[] {
  if (!query) return blocks;
  const needle = query.toLowerCase();
  return blocks.filter((block) => block.toLowerCase().includes(needle));
}

/** OptionsDialog.cs:175-182 —— 打开命令帮助浮窗（680×510）。 */
export function openCommandHelp(): void {
  overlay.push({
    title: "控制台命令帮助",
    width: 680,
    height: 510,
    render: () => <HelpBody />,
  });
}

function HelpBody() {
  const s = useStyles();
  const [blocks, setBlocks] = useState<string[] | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let alive = true;
    fetch(COMMAND_HELP_PATH)
      .then((res) => (res.ok ? res.text() : Promise.reject(new Error(String(res.status)))))
      .then((text) => alive && setBlocks(splitCommandHelp(text)))
      // OptionsDialog.cs:178 File.ReadAllText 抛异常 → BridgeWindow.xaml.cs:49 的 Guard → ShowNotice(ex.Message)
      .catch((error: unknown) => {
        if (!alive) return;
        setBlocks([]);
        showNotice("未找到 theme/command-help.txt（HTTP " + (error instanceof Error ? error.message : "") + "）。");
      });
    return () => {
      alive = false;
    };
  }, []);

  if (blocks === null) return null;
  // OptionsDialog.cs:180 —— 过滤为空时正文就是空字符串，没有「没有匹配的命令。」这句
  const shown = filterCommandHelp(blocks, query);
  return (
    <div className={s.surface}>
      <div className={s.root}>
      <GameTooltip content={<span>搜索命令或说明</span>} relationship="description">
        <Input
          className={s.search}
          value={query}
          placeholder="搜索命令或说明"
          onChange={(_, data) => setQuery(data.value)}
        />
      </GameTooltip>
      <div className={s.body}>{shown.join("\n\n")}</div>
      </div>
    </div>
  );
}
