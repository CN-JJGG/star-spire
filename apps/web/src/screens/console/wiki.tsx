import { makeStyles } from "@fluentui/react-components";
import { useRef, useState } from "react";
import { DefaultAction } from "../../ui";
import { overlay } from "../../ui/overlay";
import { reportGap } from "../../diag";
import { showNotice } from "../../ui/notify";

/**
 * WikiWindow.cs:16-128 —— 资料库。
 * 基线的窗口标题、尺寸算式、顶栏配色都照抄；WebView2 换成 iframe，
 * 「WebView2 起不来就交给外部浏览器并关窗」（WikiWindow.cs:122-127）保留成 iframe 的失败分支。
 * 不是整屏路由：资料库是独立窗口，这里落成浮窗（title 由 OverlayFrame 出）。
 */

/** WikiWindow.cs:18-19 —— runtime.Root/Wiki/index.html，Web 端在 public/assets/wiki 下 */
export const WIKI_INDEX = "/assets/wiki/index.html";

const useStyles = makeStyles({
  /** WikiWindow.cs:41 —— Background rgb(6,11,20)，前景继承窗口默认 */
  /** 顶栏 14,8 内边距 + 12.5px 行 + 1px 下边 + 17 内边距：浮窗高度减掉这一截才是 iframe */
  root: { position: "absolute", inset: "0 0 0 0", top: 0, display: "flex", flexDirection: "column", height: "calc(min(100vh - 36px, 880px) - 89px)", background: "#060b14", color: "var(--ss-window-fg)" },
  /** WikiWindow.cs:45-51 bar：Background rgb(9,18,32) · 下边框 rgba(88,166,230,.35) · Padding 14,8 */
  bar: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    padding: "8px 14px",
    background: "#091220",
    borderBottom: "1px solid rgba(88,166,230,0.35)",
  },
  /** WikiWindow.cs:55-62 title：Foreground rgb(145,230,255) · FontSize 14.5 · SemiBold */
  title: { color: "#91e6ff", fontSize: "14.5px", fontWeight: 600 },
  actions: { display: "flex", alignItems: "center" },
  /** WikiWindow.cs:66-81 MakeBarBtn：Margin 6,0,0,0 · Padding 12,4 · 12.5px · AliceBlue · Cursor Hand */
  barButton: { margin: "0 0 0 6px", padding: "4px 12px", fontSize: "12.5px", color: "aliceblue", cursor: "pointer" },
  frame: { flex: 1, minHeight: 0, background: "#060b14" },
  frameBody: { width: "100%", height: "100%", border: 0, display: "block", background: "#060b14" },
});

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
      render: () => <WikiBody />,
    });
  });
}

function WikiBody() {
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
          <DefaultAction className={s.barButton} onClick={() => setNonce((n) => n + 1)}>
            刷新
          </DefaultAction>
          {/* WikiWindow.cs:84-88 —— 用系统浏览器打开 */}
          <DefaultAction className={s.barButton} onClick={() => void window.open(WIKI_INDEX, "_blank", "noopener")}>
            在浏览器中打开（网页版）
          </DefaultAction>
        </div>
      </div>
      <div className={s.frame}>
        {failed ? (
          <div
            className={s.frameBody}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              padding: 24,
              color: "#FFB4B4",
              background: "repeating-linear-gradient(45deg, #3a1111 0 6px, #2a0c0c 6px 12px)",
            }}
          >
            wiki 页面加载失败：{WIKI_INDEX}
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
