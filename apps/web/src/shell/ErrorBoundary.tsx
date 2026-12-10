import { Component, type ErrorInfo, type ReactNode } from "react";
import { reportGap } from "../diag";

/**
 * 渲染边界：删除回退的前提是边界已就位。
 *
 * strict-ledger 的结论是——全仓原本没有 ErrorBoundary，所以「回退改成抛错」的结果是整页白屏，
 * 页面不显示出错位置。这个边界把异常渲染成一条可见的缺口和一份可读的堆栈。
 */
export class ErrorBoundary extends Component<
  { children: ReactNode; where?: string },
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
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div
        role="alert"
        style={{
          position: "fixed", inset: 0, display: "grid", placeItems: "center",
          background: "#1A0B0B", color: "#FFD5D5", fontFamily: "Consolas, monospace",
          fontSize: "var(--ss-type-detail)", padding: "24px", overflow: "auto", zIndex: 2147483000,
        }}
      >
        <div style={{ maxWidth: "900px" }}>
          <div style={{ color: "#FF8080", fontWeight: 700, marginBottom: "8px" }}>
            渲染出错（{this.props.where ?? "未知位置"}）
          </div>
          <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{String(this.state.error?.stack ?? this.state.error)}</pre>
        </div>
      </div>
    );
  }
}
