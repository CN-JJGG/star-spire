import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useFrames, useLatest } from "../session/store";
import type { SettlementFrame } from "../protocol/frames";
import { usePreviewSettlementFrame } from "../dev/commanderPreview";
import SettlementScreen from "../screens/settlement";

/**
 * settlement 帧的会话级宿主 —— 任意关卡胜利结算成功后弹出单关结算页。
 *
 * 挂在整个应用上（和 DetailBridge 同层），不依赖帧路由把玩家带到哪一屏：
 * 结算帧到达时，背后照常由 FrameRouter 切到星图或战后奖励卡；结算卡盖在最上面，
 * 玩家点「继续」/ Esc 关掉后，看到的就是原本该去的地方。
 * 蒙层比 SessionChrome 高（见 settlement.css），比 Fluent 浮窗低。
 */
export function SettlementBridge() {
  const { latest } = useFrames();
  const { pathname } = useLocation();
  usePreviewSettlementFrame();
  const frame = useLatest("settlement");
  /** 已关掉的那一帧（按对象比，避免新会话 seq 重新从 1 开始时误判）。 */
  const [dismissed, setDismissed] = useState<SettlementFrame | null>(null);
  const inSession = /^\/session\/[^/]+\//.test(pathname);
  const active = !!frame && frame !== dismissed && inSession;

  useEffect(() => {
    if (!active) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (frame) setDismissed(frame);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [active, frame]);

  if (!frame || !active) return null;
  const choice = latest.choices;
  const rewardPending = !!choice && choice.seq > frame.seq && "command" in choice && choice.command === "reward";

  return (
    <div className="ss-settlement-layer" role="dialog" aria-modal="true" aria-label="关卡结算">
      <SettlementScreen frame={frame} rewardPending={rewardPending} onContinue={() => setDismissed(frame)} />
    </div>
  );
}
