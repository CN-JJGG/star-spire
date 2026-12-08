import { useEffect } from "react";
import { frames } from "../session/store";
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

/**
 * 把帧循环里「弹提示」的两类帧接到浮窗上（BridgeWindow.xaml.cs:111-114）：
 * notice → 提示框；error → 异常出口，同样走提示框。
 * 挂在 App 里一次即可。
 */
export function NoticeBridge() {
  const stateFrames = () => frames.getSnapshot().notice;
  useEffect(() => {
    const unsub = frames.subscribe(() => {
      const notice = stateFrames();
      if (notice) showNotice(notice.message);
    });
    return () => {
      unsub();
    };
  }, []);
  return null;
}
