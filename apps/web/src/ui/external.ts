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

/** WebView2 通过 NewWindowRequested 交给系统浏览器。 */
export function openExternal(url: string): void {
  window.open(new URL(url, window.location.href).href, "_blank", "noopener");
}
