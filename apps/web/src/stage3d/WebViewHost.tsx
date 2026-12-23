import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { pub } from "../ui/paths";
import { READY } from "./messages";
import { deliverPrefetch, type PrefetchSource, type PrefetchTarget } from "./prefetch";
import { STAGE_SHIM } from "./shim";

/** CommanderStage.cs:90 —— 基线等 40 秒才判定舞台失败；这里沿用同一数值，超时不得短于它。 */
const HANDSHAKE_MS = 40000;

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
  /**
   * 页面随后会请求的资源（见 `stage3d/prefetch`）：宿主在页面写入 iframe 后预取并
   * 转入桩缓存，页面的 `fetch` 可直接命中，不再重复下载。
   * 传入函数时需自行 memo（保持引用一致），否则每次渲染都会重新预热。
   */
  prefetch?: PrefetchSource;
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
  { page, onReady, onMessage, onFail, fallback, title, className, style, note, inert, prefetch }: WebViewHostProps,
  ref: React.ForwardedRef<WebViewHostHandle>,
) {
  const frame = useRef<HTMLIFrameElement>(null);

  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  /** 页面写入 iframe 的次数；预取需在桩（页面中第一段脚本）安装完成后投递。 */
  const [written, setWritten] = useState(0);
  /** 当前 iframe 文档已投递的资源 URL；清单随单位或装配变化时仅补投新增项。 */
  const delivered = useRef<Set<string>>(new Set());
  /** 页面注册的 chrome.webview 监听器；宿主 → 页面就走这里（postMessage 到 iframe 内部是够不到的）。 */
  const listeners = useRef<((event: { data: unknown }) => void)[]>([]);
  /** ready 之前发的消息先排队（WebView2 的 postMessage 在页面注册监听前到达会排队在页面侧）。 */
  const queued = useRef<unknown[]>([]);
  const [pageError, setPageError] = useState<string | null>(null); // 页面自己报的错（stage.js:196）
  const live = useRef({ onReady, onMessage, onFail });
  live.current = { onReady, onMessage, onFail };
  useImperativeHandle(
    ref,
    () => ({
      postMessage: (data: unknown) => {
        // 桩在页面内部，宿主只负责把消息投进 iframe；由 iframe 里的监听分发给页面处理器。
        const target = frame.current?.contentWindow;
        if (!target) {
          queued.current.push(data);
          return;
        }
        target.postMessage(data, window.location.origin);
      },
    }),
    [ready],
  );

  // ready 落定后补发排队消息：onReady 回调里调 postMessage 时 ready 还是 false，
  // 那条消息会进队列；不在这里补发就等于永远丢掉（表现为"页面握手成功但模型不出来"）。
  // 宿主在 iframe 挂上之前的消息，等 ready 后补投（页面此时已经注册好监听）
  useEffect(() => {
    if (!ready) return;
    const target = frame.current?.contentWindow;
    if (!target) return;
    const pending = queued.current.splice(0);
    for (const item of pending) target.postMessage(item, window.location.origin);
  }, [ready]);

  // 预取资源在页面写入 iframe（桩已安装）后投递，使页面的 fetch 能够命中缓存。
  // 与握手独立：在页面 ready 之前到达，页面首次请求时资源已在缓存中。
  useEffect(() => {
    if (!written || !prefetch) return;
    let cancelled = false;
    void (async () => {
      try {
        const urls = typeof prefetch === "function" ? await prefetch() : prefetch;
        const target = frame.current?.contentWindow;
        if (cancelled || !target || !urls?.length) return;
        const fresh = urls.filter((url) => !delivered.current.has(url));
        for (const url of fresh) delivered.current.add(url);
        await deliverPrefetch(target as unknown as PrefetchTarget, fresh);
      } catch {
        // 预热失败时由页面自行请求
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [written, prefetch]);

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
    // 页面侧要有一个 window.chrome.webview。它必须**活在 iframe 里**：
    // 页面调 host.postMessage 时，消息要以 iframe 的 window 为 source 发到 parent；
    // 如果在父窗口的闭包里定义，window.postMessage 就成了"父窗口发给自己"，event.source 永远对不上。
    // 因此将桩（stage3d/shim）以内联 <script> 注入页面 HTML（见 doc.write 部分），宿主仅负责收发消息。
    listeners.current = [];
    const receive = (event: MessageEvent) => {
      if (event.origin !== origin || event.source !== win) return; // PrimalPreview.cs:79、CommanderStage.cs:58
      const data = event.data;
      if (data && (data as { type?: string }).type === READY) {
        // 握手成功就不再等那 40 秒：常驻舞台在首页停超过 40 秒时，计时器会把已经好的 iframe 误判成失败拆掉
        window.clearTimeout(timer);
        setReady(true);
        live.current.onReady?.();
        // 排队消息由下面的 effect 在 ready 落定后补发（这里还在同一个 tick，ready 状态尚未生效）
      }
      // 页面自己报的失败（stage.js:196 的 {type:'failed',error}）上浮到舞台提示
      const reason = (data as { type?: string; error?: string } | null)?.error;
      if ((data as { type?: string } | null)?.type === "failed" && typeof reason === "string") {
        setPageError(reason);
      }
      live.current.onMessage?.(data);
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
        // <base> 得落在 doctype 之后（有 <head> 就放进 <head>）：顶在最前面会把文档挤成怪异模式
        const withBase = /<head>/i.test(html)
          ? html.replace(/<head>/i, `<head>${base}`)
          : /<!doctype[^>]*>/i.test(html)
            ? html.replace(/<!doctype[^>]*>/i, (doctype) => `${doctype}${base}`)
            : base + html;
        // stage.html 没有 <html>/<head>，只有前置的 <base> 才能约束其相对 import。
        // 桩（chrome.webview 与预取缓存）必须位于页面首段脚本之前：页面加载时即会发起 fetch。
        doc.write(/<script/i.test(withBase) ? withBase.replace(/<script/i, STAGE_SHIM + "<script") : withBase + STAGE_SHIM);
        doc.close();
        delivered.current = new Set(); // 新文档，重置已投递记录
        setWritten((count) => count + 1); // 桩已就绪，可投递预取资源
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
      {/* 兜底内容只在握手失败后出现：它通常带「缺口登记」，握手期间挂出来会把正常的 3D 页误报成缺口 */}
      {failed ? fallback : null}
      {failed ? null : (
        <iframe
          ref={frame}
          src="about:blank"
          title={title}
          tabIndex={-1} // 原版 WebView2 是 Focusable=false（CommanderStage.cs:37）
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", border: 0, opacity: ready ? 1 : 0 }}
        />
      )}
      {failed ? note : pageError ? (<>{note}：{pageError}</>) : null}
    </div>
  );
}

export const WebViewHost = forwardRef(WebViewHostInner);
