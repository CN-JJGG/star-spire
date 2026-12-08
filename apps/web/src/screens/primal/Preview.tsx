/**
 * 3D 预览 —— 照 基线源代码/Desktop/PrimalPreview.cs 移植。
 *
 * 页面与宿主的握手、chrome.webview shim、失败兜底都在 `stage3d/WebViewHost`；
 * 这里只把 React 的 props 翻译成页面消息（PrimalPreview.cs:28-44），消息体一字不改。
 * 页面缺失 / 3 秒不握手 → 静态背景 + 提示，不白屏。
 */
import { useEffect, useRef, useState } from "react";
import { pub } from "../../ui/paths";
import { reportGap } from "../../diag";
import { WebViewHost } from "../../stage3d/WebViewHost";
import type { PrimalScene } from "../../stage3d/messages";

/** PrimalPreview.cs:11-12 —— Page = .../Theme/Commanders/primal/scene.html */
const SCENE = "theme/Commanders/primal/scene.html";

/**
 * 3D 预览打不开时的占位：红叉方块 + 缺口登记。
 * **不拿星空图顶替** —— 替补会把缺图藏起来。
 */
function PreviewMissing() {
  reportGap({ kind: "asset", where: "primal/preview", expected: pub(SCENE), got: "3D 预览未能打开" });
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "repeating-linear-gradient(45deg, #3a1111 0 6px, #2a0c0c 6px 12px)",
        border: "1px solid #FF6B6B",
      }}
    >
      <span style={{ color: "#FFB4B4", fontSize: 12 }}>✕ 3D 预览缺失：{pub(SCENE)}</span>
    </div>
  );
}

export interface PreviewCommand {
  op: string;
  value?: string | null;
  /** 递增序号，保证同一 op 连发两次也能触发。 */
  seq: number;
}

export interface PreviewHover {
  slot: string;
  index: number;
  seq: number;
}

export function Preview({
  config,
  visible,
  command,
  hover,
  onModel,
  onPick,
  onHover,
  onError,
}: {
  config: PrimalScene | null;
  /** PrimalPreview.cs:28-30 —— 场景只在「激活 + 可见」时 resume。 */
  visible: boolean;
  command: PreviewCommand | null;
  hover: PreviewHover | null;
  onModel: (clips: string[]) => void;
  onPick: (slot: string, index: number) => void;
  onHover: (slot: string, index: number) => void;
  onError: (message: string) => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);

  const post = (message: object) => frame.current?.contentWindow?.postMessage(message, window.location.origin);

  // PrimalPreview.cs:78-89 —— 只处理页面发来的那几种 type（ready 由宿主处理）。
  const onMessage = (data: unknown) => {
    const m = (data ?? {}) as { type?: string; slot?: string; index?: number; clips?: string[]; message?: string };
    switch (m.type) {
      case "model":
        onModel(m.clips ?? []);
        break;
      case "pick":
        onPick(m.slot ?? "", m.index ?? -1);
        break;
      case "hover":
        onHover(m.slot ?? "", m.index ?? -1);
        break;
      case "error":
        onError("模型预览：" + (m.message ?? ""));
        break;
      default:
        break;
    }
  };

  // 行 83 —— ready 时补发场景配置，再同步一次可见性。
  useEffect(() => {
    if (ready && config) post({ op: "scene", value: config });
  }, [ready, config]);

  // 行 28-30 SendVisibility
  useEffect(() => {
    if (ready) post({ op: visible ? "resume" : "pause" });
  }, [ready, visible]);

  // 行 38-40 Command(op, value)
  useEffect(() => {
    if (ready && command) post({ op: command.op, value: command.value ?? null });
  }, [ready, command]);

  // 行 42-44 Hover(slot, index)
  useEffect(() => {
    if (ready && hover) post({ op: "hover", value: { slot: hover.slot, index: hover.index } });
  }, [ready, hover]);

  return (
    <WebViewHost
      page={SCENE}
      title="原始进化腔 3D 预览"
      style={{ position: "absolute", inset: 0, background: "#0d1d20" }} // PrimalPreview.cs:49 DefaultBackgroundColor(13,29,32)
      // 打不开就画红叉占位并登记缺口；拿星空图顶上会把缺图藏起来。
      fallback={<PreviewMissing />}
      note={
        <span style={{ position: "absolute", left: 12, bottom: 10, padding: "2px 6px", fontSize: 12, color: "#a8c8da", background: "rgba(7,17,27,0.55)" }}>
          3D 预览无法打开（缺口已登记）。
        </span>
      }
      onReady={() => setReady(true)}
      onMessage={onMessage}
      onFail={(reason) => onError("模型预览：" + reason)}
    />
  );
}
