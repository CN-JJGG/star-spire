import { useEffect, useRef } from "react";
import type { EventDetailFrame, Frame, RouteFrame } from "../protocol/frames";
import { EventDetail } from "../screens/story/EventDetail";
import { field } from "../screens/story/parts";
import { useSession } from "../session/client";
import { frames } from "../session/store";
import { overlay } from "../ui";

/**
 * event_detail 帧的会话级宿主（BridgeWindow.xaml.cs:97 / Encounter.cs:52-81）。
 *
 * 基线把 `case "event_detail": ShowEventDetail(msg)` 放在会话主帧循环里：来一帧开一扇，
 * 与当前停在哪块面板无关，也不会因为「重进某屏」再弹一次（audit2/10 M4）。
 * 这里同样只消费**刚到的那一帧**（store.last），不读 latest —— latest 是永久归档，
 * 用它做依赖会让历史详情在每次重挂载 / 后续任意帧刷新时重放，正是游戏中误弹的根因。
 *
 * 悬停取说明的帧（source="hover"，见 story/RelicTip.tsx）只喂说明卡，不开浮窗；
 * 点击要来的详情（source 为空）照旧开 540×450 的浮窗。
 */
let consumed: Frame | null = null;

export function DetailBridge() {
  const { send } = useSession();
  // 事件订阅只挂一次，回调里始终用最新的 send（会话重连后函数可能换新）。
  const latestSend = useRef(send);
  latestSend.current = send;

  useEffect(() => {
    const consume = () => {
      const { last, latest } = frames.getSnapshot();
      if (!last || last.event !== "event_detail" || last === consumed) return;
      consumed = last;
      const detail = last as EventDetailFrame;
      if (detail.source === "hover") return;
      overlay.push({
        title: field(detail.title),
        width: 540,
        height: 450,
        payload: "event-detail:" + detail.seq,
        render: (handle) => (
          <EventDetail
            frame={detail}
            commander={(latest.route as RouteFrame | undefined)?.commander ?? "raynor"}
            send={latestSend.current}
            close={handle.close}
          />
        ),
      });
    };
    const unsubscribe = frames.subscribe(consume);
    return () => {
      unsubscribe();
    };
  }, []);

  return null;
}
