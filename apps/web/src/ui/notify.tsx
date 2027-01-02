import { useEffect } from "react";
import { frames, type FrameState } from "../session/store";
import { HudButton, HudNotice } from "./hud";
import { overlay } from "./overlay";

/**
 * ShowNotice —— 照 OverlayPanel.cs 的 ShowNotice（BridgeWindow 的嵌套类）：
 * 同一句提示在栈顶已经弹着就不再叠一扇（OverlayPanel.cs:60-61），否则开一扇 530×270 的浮窗。
 */
export function showNotice(message: string, title = "星际尖塔") {
  if (!message.trim()) return;
  if (overlay.topPayload() === message) return;
  overlay.push({
    title,
    payload: message,
    width: 530,
    height: 270,
    render: (handle) => (
      <HudNotice
        feedback
        message={message}
        actions={
          <HudButton tone="hero" block={false} autoFocus onClick={handle.close}>
            确定
          </HudButton>
        }
      />
    ),
  });
}

let consumedNotice: FrameState["notice"] = null;

/** 把 notice 帧接到浮窗上（BridgeWindow.xaml.cs:111-113）。 */
export function NoticeBridge() {
  useEffect(() => {
    const consume = () => {
      const { notice } = frames.getSnapshot();
      // 每次 push notice 都会创建新对象，普通帧和状态更新会保留原对象。
      if (notice === consumedNotice) return;
      consumedNotice = notice;
      if (notice) showNotice(notice.message);
    };
    const unsubscribe = frames.subscribe(consume);
    consume();
    return () => {
      unsubscribe();
    };
  }, []);
  return null;
}
