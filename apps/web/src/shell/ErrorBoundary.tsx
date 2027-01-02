import { Component, type ErrorInfo, type ReactNode } from "react";
import { reportGap } from "../diag";
import { FeedbackLink } from "../ui/FeedbackLink";

const loadError = /dynamically imported module|module script failed|loading chunk|unable to preload css/i;

async function newerEntry(): Promise<string | null> {
  const script = 'script[type="module"][src]';
  const current = document.querySelector<HTMLScriptElement>(script)?.getAttribute("src");
  if (!current?.startsWith("/static/")) return null;
  const response = await fetch("/", { cache: "no-store" });
  if (!response.ok) return null;
  const fresh = new DOMParser().parseFromString(await response.text(), "text/html")
    .querySelector(script)?.getAttribute("src");
  return fresh?.startsWith("/static/") && fresh !== current ? fresh : null;
}

/**
 * 渲染边界：删除回退的前提是边界已就位。
 *
 * strict-ledger 的结论是——全仓原本没有 ErrorBoundary，所以「回退改成抛错」的结果是整页白屏，
 * 页面不显示出错位置。这个边界把异常渲染成一条可见的缺口和一份可读的堆栈。
 */
export class ErrorBoundary extends Component<
  { children: ReactNode; where?: string; route?: string },
  { error: Error | null }
> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    reportGap({
      kind: "protocol",
      where: this.props.where ?? "渲染",
      expected: "正常渲染",
      got: error.message,
      source: (info.componentStack ?? "").split("\n")[1]?.trim(),
    });
    console.error("[render]", this.props.where ?? "渲染", error, info.componentStack);
    // An open setup or home page may reference chunks from the previous build.
    // Only refresh automatically when a newer entry point is actually published.
    const path = this.props.route;
    if (loadError.test(error.message) && (path === "/setup" || path === "/home" || path === "/")) {
      void newerEntry().then((entry) => {
        if (!entry || this.props.route !== path || !this.state.error) return;
        const key = "ss-render-reload";
        if (sessionStorage.getItem(key) === entry) return;
        sessionStorage.setItem(key, entry);
        location.reload();
      }).catch(() => undefined);
    }
  }

  componentDidUpdate(previous: Readonly<{ route?: string }>) {
    if (this.state.error && previous.route !== this.props.route) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div
        role="alert"
        style={{
          position: "fixed", inset: 0, display: "grid", placeItems: "center",
          background: "#1A0B0B", color: "#FFD5D5", fontFamily: "var(--ss-font-code)",
          fontSize: "var(--ss-type-detail)", padding: "24px", overflow: "auto", zIndex: 2147483000,
        }}
      >
        <div style={{ maxWidth: "900px" }}>
          <div style={{ color: "#FF8080", fontWeight: 700, marginBottom: "8px" }}>
            渲染出错（{this.props.where ?? "未知位置"}）
          </div>
          <p>{this.state.error.message}</p>
          <button type="button" onClick={() => location.reload()}>重新载入界面</button>
          <div style={{ marginTop: "12px" }}>
            <FeedbackLink />
          </div>
          <details style={{ marginTop: 12 }}>
            <summary>错误详情</summary>
            <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{String(this.state.error.stack ?? this.state.error)}</pre>
          </details>
        </div>
      </div>
    );
  }
}
