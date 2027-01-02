import { makeStyles } from "@fluentui/react-components";
import { useRef, useState } from "react";
import { FeedbackLink, HudButton } from "../../ui";
import { overlay } from "../../ui/overlay";
import { reportGap } from "../../diag";
import { showNotice } from "../../ui/notify";
import { WIKI_INDEX } from "../../ui/paths";

/**
 * WikiWindow.cs:16-128 —— 资料库。
 * 基线的窗口标题、尺寸算式、顶栏配色都照抄；WebView2 换成 iframe，
 * 「WebView2 起不来就交给外部浏览器并关窗」（WikiWindow.cs:122-127）保留成 iframe 的失败分支。
 * 不是整屏路由：资料库是独立窗口，这里落成浮窗（title 由 OverlayFrame 出）。
 * 基线的「在浏览器中打开」按钮已删（WikiWindow.cs:84-88）：启动器本身就是网页，再开一个浏览器窗口没有意义。
 */

const useStyles = makeStyles({
  /**
   * WikiWindow.cs:41 —— 前景继承窗口默认。
   * 浮窗外框（HudFrame）自带标题、分隔线与内边距，正文按内容收高，所以窗口的宽高要在这里算出来：
   * 宽 = openWiki 的 width（:37）减掉外框正文左右各 18px 的内边距，
   * 高 = 浮窗高度（:38）减掉外框的标题、分隔线与内边距。
   */
  root: {
    display: "flex",
    flexDirection: "column",
    width: "calc(clamp(1080px, 92vw, 1380px) - 36px)",
    height: "calc(clamp(680px, 90vh, 880px) - 90px)",
    minHeight: 0,
    background: "var(--ss-input-bg)",
    color: "var(--ss-window-fg)",
  },
  /** WikiWindow.cs:45-51 bar：顶栏 · 下边框 · Padding 14,8 */
  bar: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "12px",
    flex: "none",
    padding: "8px 14px",
    background: "var(--ss-overlay-bg)",
    borderBottom: "1px solid var(--ss-hud-border)",
  },
  /** WikiWindow.cs:55-62 title：FontSize 14.5 · SemiBold */
  title: { color: "var(--ss-overlay-title-fg)", fontSize: "var(--ss-type-body)", fontWeight: 600, letterSpacing: "0.06em" },
  actions: { display: "flex", alignItems: "center", gap: "8px" },
  frame: { flex: 1, minHeight: 0, background: "#060b14" },
  frameBody: { width: "100%", height: "100%", border: 0, display: "block", background: "#060b14" },
});

/** WikiWindow.cs:66-81 MakeBarBtn —— 顶栏按钮收窄到 30px 高、按内容宽 */
const TOOLBAR_BUTTON = { ["--_h" as string]: "30px", ["--_min" as string]: "0px", ["--_fs" as string]: "13px" };

/**
 * 右上角的关闭叉：和「刷新」同一套工具栏高度，但去掉文字按钮的左右内边距、按 --_min 收成 30×30 的方键。
 * 字号与工具栏一致，字距归零，单个 ✕ 才在方键里居中。
 */
const CLOSE_BUTTON = {
  ["--_h" as string]: "30px",
  ["--_min" as string]: "30px",
  ["--_fs" as string]: "13px",
  paddingInline: "0px",
  letterSpacing: "0px",
};

let wikiId: string | null = null;

/**
 * WikiWindow.cs:20-24 的 File.Exists 判断。
 * 开发服务器对不存在的静态文件会回落到 SPA 首页（同样是 200 + text/html），
 * 所以除响应 ok 之外，还要排除「载到的是本应用首页」这一种。
 */
async function wikiExists(): Promise<boolean> {
  try {
    const res = await fetch(WIKI_INDEX, { headers: { accept: "text/html" } });
    if (!res.ok) return false;
    const text = await res.text();
    return !text.includes('id="root"');
  } catch {
    return false;
  }
}

/**
 * WikiWindow.cs:16-42 —— 先查文件（不存在就只弹提示、不建窗），再开窗。
 * WikiWindow.cs:26-32：已经开着就只激活那一扇，不叠第二扇。
 */
export function openWiki(): void {
  if (wikiId && overlay.getSnapshot().stack.some((entry) => entry.id === wikiId)) return;
  void wikiExists().then((found) => {
    if (!found) {
      showNotice("未找到 Wiki/index.html 文件。", "资料库"); // :20-24
      return;
    }
    const width = Math.max(1080, Math.min(1380, Math.round(window.innerWidth * 0.92))); // :37
    const height = Math.max(680, Math.min(880, Math.round(window.innerHeight * 0.9))); // :38
    wikiId = overlay.push({
      title: "星际尖塔 · 战术资料库 Wiki", // :36
      width,
      height,
      render: (handle) => <WikiBody onClose={() => handle.close()} />,
    });
  });
}

function WikiBody({ onClose }: { onClose: () => void }) {
  const s = useStyles();
  const [nonce, setNonce] = useState(0);
  const view = useRef<HTMLIFrameElement>(null);

  /** iframe 加载失败：登记缺口，原位显示错误文案；**不替换成别的内容**。 */
  const [failed, setFailed] = useState(false);
  const onFrameError = () => {
    reportGap({ kind: "asset", where: "console/wiki", expected: WIKI_INDEX, got: "iframe 加载失败" });
    setFailed(true);
  };

  return (
    <div className={s.root}>
      <div className={s.bar}>
        <div className={s.title}>星际尖塔 · 内置战术资料库</div>
        <div className={s.actions}>
          {/* WikiWindow.cs:83 —— 刷新只重载页面本身，不再跑一次存在性判断 */}
          <HudButton tone="action" block={false} style={TOOLBAR_BUTTON} onClick={() => setNonce((n) => n + 1)}>
            刷新
          </HudButton>
          {/* 基线的资料库是独立 WPF 窗口、自带标题栏关闭键；这里落成浮窗，右上角补一颗关闭叉（OverlayPanel.cs:38 Close） */}
          <HudButton
            tone="action"
            block={false}
            style={CLOSE_BUTTON}
            aria-label="关闭资料库"
            title="关闭"
            onClick={onClose}
          >
            ✕
          </HudButton>
        </div>
      </div>
      <div className={s.frame}>
        {failed ? (
          <div
            className={s.frameBody}
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 12,
              padding: 24,
              color: "#FFB4B4",
              background: "repeating-linear-gradient(45deg, #3a1111 0 6px, #2a0c0c 6px 12px)",
            }}
          >
            <span>wiki 页面加载失败：{WIKI_INDEX}</span>
            <FeedbackLink />
          </div>
        ) : (
          <iframe
            key={nonce}
            ref={view}
            className={s.frameBody}
            src={WIKI_INDEX}
            title="星际尖塔 · 战术资料库"
            onError={onFrameError}
          />
        )}
      </div>
    </div>
  );
}
