/**
 * 打开一个站外地址。
 *
 * 网页版：开一个独立标签页（window.open）。
 * WebView2 外壳里没有标签页可开：把地址交给外壳（window.chrome.webview.postMessage），
 * 由外壳用系统浏览器打开。外壳还没接这条消息之前，这里只负责把话说对、把消息发出去。
 */
type WebViewHost = { postMessage(message: unknown): void };

const webViewHost = (): WebViewHost | undefined =>
  typeof window === "undefined" ? undefined : (window as { chrome?: { webview?: WebViewHost } }).chrome?.webview;

/** 是否跑在 WebView2 外壳里（浏览器里 window.chrome 没有 webview）。 */
export function inWebViewShell(): boolean {
  return webViewHost() !== undefined;
}

/** 浏览器只允许脚本关闭部分标签页，由调用方提示其余情况。 */
export function quitApplication(onBlocked: () => void): void {
  const host = webViewHost();
  if (host) {
    host.postMessage("close-window");
    return;
  }
  window.close();
  if (!window.closed) onBlocked();
}

/** 外壳里交给外壳开系统浏览器；浏览器里开一个独立标签页。 */
export function openExternal(url: string): void {
  const host = webViewHost();
  if (host) {
    host.postMessage({ type: "open-external", url });
    return;
  }
  window.open(url, "_blank", "noopener");
}
