import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { pub } from "../ui/paths";
import { READY } from "./messages";

/** 3 秒收不到 ready 就兜底（CommanderStage.cs:90 在 WebView2 上等 40 秒，浏览器里首帧远快于它）。 */
const HANDSHAKE_MS = 3000;

export type WebViewHostHandle = { postMessage: (data: unknown) => void };

export type WebViewHostProps = {
  /** public/ 下的页面，经 pub() 取绝对地址，例如 `theme/Commanders/stage.html`。 */
  page: string;
  /** 页面已握手，可以开始发消息（基线 readiness 事件）。 */
  onReady?: () => void;
  /** 页面发来的消息，已确认来自本 iframe。 */
  onMessage?: (data: unknown) => void;
  /** 收不到 ready / 页面打不开：照 CommanderLobby.cs:116-123 换成静态立绘。 */
  onFail?: (reason: string) => void;
  /** 兜底内容（立绘 / 背景图）；没给就留空。 */
  fallback?: ReactNode;
  title: string;
  className?: string;
  style?: CSSProperties;

  /** 失败时舞台上的提示行，例如「模型暂时无法播放，已显示指挥官立绘。」。 */
  note?: ReactNode;
  /** 舞台只做装饰、不接鼠标（CommanderStage.cs:37 Focusable=false / IsHitTestVisible=false）。 */
  inert?: boolean;
};

/**
 * 握手期间 iframe 是全透明的，但透明的框照样吃鼠标（定格一帧在会盖住下面的立绘）。
 * 属性选择器优先级更高，压得住 Fluent 的原子类 —— 失败时整棵子树改挂 data-failed，也就跟着撤销。
 */
const GHOST = "[data-stage]:not([data-failed]) iframe, [data-stage]:not([data-failed]) iframe { pointer-events: none }";

/**
 * 3D 页面的宿主（CommanderStage.cs:52-89、PrimalPreview.cs:46-91 的共同部分）。
 *
 * 基线是 WebView2 载 `window.chrome.webview` 页面；浏览器里没有这个对象，所以：
 * iframe（about:blank）→ 注入 chrome.webview（消息转成 window.postMessage）→ document.write 页面原文，
 * 并把 `<base href>` 指到页面所在目录，好让 `./stage.js` 之类的相对引用照旧解析。
 * 页面文件一个字不动。
 *
 * 宿主 → 页面：调用方拿 ref 调 `postMessage`。基线 CommanderStage.cs:138-147 的 Post 是无条件写，
 * 这里只在 ready 之后发：WebView2 的 postMessage 在页面注册监听前到达也会排队，而普通的
 * window.postMessage 会直接丢掉，两边不等价的地方就在这里。
 */
export function WebViewHostInner(
  { page, onReady, onMessage, onFail, fallback, title, className, style, note, inert }: WebViewHostProps,
  ref: React.ForwardedRef<WebViewHostHandle>,
) {
  const frame = useRef<HTMLIFrameElement>(null);

  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [pageNote, setPageNote] = useState<string | null>(null); // 页面自己报的错（stage.js:196）
  const hostNote = useRef(note);
  hostNote.current = note;
  const live = useRef({ onReady, onMessage, onFail });
  live.current = { onReady, onMessage, onFail };
  useImperativeHandle(ref, () => ({ postMessage: (data) => frame.current?.contentWindow?.postMessage(data, window.location.origin) }), []);

  useEffect(() => {
    const win = frame.current?.contentWindow as (Window & { chrome?: unknown }) | null;
    if (!win) return;
    let cancelled = false;
    const origin = window.location.origin;
    const fail = (reason: string) => {
      if (cancelled) return;
      setFailed(true);
      live.current.onFail?.(reason);
    };
    // WebView2 的窗口对象：页面发 → 转成 window.postMessage 给宿主；宿主发 → 进页面注册的监听。
    const listeners: ((event: { data: unknown }) => void)[] = [];
    win.chrome = {
      webview: {
        postMessage: (data: unknown) => {
          // 页面的诊断提示（stage.js:196 的 failed）上浮到舞台，免得状态只躺在 devtools 里
          const reason = (data as { type?: string; error?: string } | null)?.error;
          if (typeof reason === "string") setPageNote(hostNote.current ? `${hostNote.current}：${reason}` : reason);
          win.postMessage(data, origin);
        },
        addEventListener: (_type: string, handler: (event: { data: unknown }) => void) => listeners.push(handler),
      },
    };
    const receive = (event: MessageEvent) => {
      if (event.origin !== origin || event.source !== win) return; // PrimalPreview.cs:79、CommanderStage.cs:58
      const data = event.data;
      if (data && (data as { type?: string }).type === READY) {
        setReady(true);
        live.current.onReady?.();
      }
      live.current.onMessage?.(data);
      for (const handler of listeners) handler({ data });
    };
    window.addEventListener("message", receive);
    const timer = window.setTimeout(() => fail("3 秒内没有收到 ready"), HANDSHAKE_MS);
    const url = pub(page);
    fetch(url)
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(String(r.status)))))
      .then((html) => {
        if (cancelled) return;
        const doc = win.document;
        doc.open();
        // 页面用 `./stage.js` 这类相对地址；about:blank 下会解析到本站根，补 <base> 让它们落回页面目录
        const base = `<base href="${url.slice(0, url.lastIndexOf("/") + 1)}">`;
        // stage.html 没有 <html>/<head>，只有前置的 <base> 才压得住它自己的相对 import
        doc.write(/<head>/i.test(html) ? html.replace(/<head>/i, `<head>${base}`) : base + html);
        doc.close();
      })
      .catch(() => fail(`页面不存在：${url}`));
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      window.removeEventListener("message", receive);
    };
  }, [page]);

  return (
    <div
      className={className}
      data-stage={inert ? "" : undefined}
      data-failed={failed ? "" : undefined}
      style={{ position: "absolute", overflow: "hidden", ...style }}
    >
      {inert ? <style>{GHOST}</style> : null}
      {fallback}
      {failed ? null : (
        <iframe
          ref={frame}
          src="about:blank"
          title={title}
          tabIndex={-1} // 原版 WebView2 是 Focusable=false（CommanderStage.cs:37）
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", border: 0, opacity: ready ? 1 : 0 }}
        />
      )}
      {(failed ? note : null) ?? pageNote}
    </div>
  );
}

export const WebViewHost = forwardRef(WebViewHostInner);
