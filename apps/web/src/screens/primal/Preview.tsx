import type { DragCycle } from "./types";
/**
 * 3D 预览 —— 照 基线源代码/Desktop/PrimalPreview.cs 移植。
 *
 * 页面与宿主的握手、chrome.webview shim、失败兜底都在 `stage3d/WebViewHost`；
 * 这里把 React 的 props 和全局画面设置同步给预览页。
 * 页面缺失 / 3 秒不握手 → 占位 + 提示，不白屏。
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { pub } from "../../ui/paths";
import { reportGap } from "../../diag";
import { WebViewHost, type WebViewHostHandle } from "../../stage3d/WebViewHost";
import type { PrimalScene } from "../../stage3d/messages";
import { primalStageAssets } from "../../stage3d/prefetch";
import { useDisplay } from "../settings/display";
import { motion } from "../../ui/anim";

const SCENE = "commander-stage/v1/primal/scene.html";

/**
 * 3D 预览打不开时的占位 + 缺口登记。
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
        background: "var(--ck-bg)",
        border: "1px solid var(--ck-danger)",
      }}
    >
      <span style={{ color: "var(--ck-danger)", fontSize: "var(--ss-type-detail)" }}>✕ 3D 预览缺失：{pub(SCENE)}</span>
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
  targets, onOrgan,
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
  targets: string[] | null;
  onOrgan: (action: string, slot: string, drag?: DragCycle) => void;
  onModel: (clips: string[]) => void;
  onPick: (slot: string, index: number) => void;
  onHover: (slot: string, index: number) => void;
  onError: (message: string) => void;
}) {
  const frame = useRef<WebViewHostHandle>(null);
  const [ready, setReady] = useState(false);
  const { fps, effects } = useDisplay();

  const post = (message: object) => frame.current?.postMessage(message);

  // 页面加载时即请求的三份清单与当前单位模型：先由宿主取回并转入 iframe，
  // 避免等待 three.js 与清单加载完成后才开始下载 GLB（见 stage3d/prefetch）。
  const prefetch = useCallback(
    () => primalStageAssets(config?.unit ?? null, config?.stage ?? "young"),
    [config?.unit, config?.stage],
  );

  // PrimalPreview.cs:78-89 —— 只处理页面发来的那几种 type（ready 由宿主处理）。
  const onMessage = (data: unknown) => {
    const m = (data ?? {}) as { type?: string; slot?: string; index?: number; clips?: string[]; message?: string };
    switch (m.type) {
      case "organ": {
        const msg = data as { action: string; slot: string; drag?: DragCycle };
        onOrgan(msg.action, msg.slot, msg.drag);
        break;
      }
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

  useEffect(() => {
    if (!ready) return;
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const update = () => post({ op: "display", value: { fps, motion: effects && motion.enabled } });
    update();
    media?.addEventListener("change", update);
    return () => media?.removeEventListener("change", update);
  }, [ready, fps, effects]);

  // 行 83 —— ready 时补发场景配置，再同步一次可见性。
  useEffect(() => {
    if (ready && config) post({ op: "scene", value: config });
  }, [ready, config]);

  useEffect(() => {
    if (ready) post({ op: "targets", value: targets });
  }, [ready, targets]);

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
      ref={frame}
      page={SCENE}
      title="原始进化腔 3D 预览"
      prefetch={prefetch}
      style={{ position: "absolute", inset: 0, background: "var(--ck-bg)" }}
      // 打不开就画占位并登记缺口；拿星空图顶上会把缺图藏起来。
      fallback={<PreviewMissing />}
      note={
        <span
          style={{
            position: "absolute",
            left: 12,
            bottom: 10,
            padding: "2px 6px",
            fontSize: "var(--ss-type-detail)",
            color: "var(--ck-fg-dim)",
            background: "var(--ck-surface-2)",
          }}
        >
          3D 预览无法打开（缺口已登记）。
        </span>
      }
      onReady={() => setReady(true)}
      onMessage={onMessage}
      onFail={(reason) => onError("模型预览：" + reason)}
    />
  );
}
