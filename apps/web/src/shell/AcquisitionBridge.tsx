import { useCallback, useEffect, useSyncExternalStore } from "react";
import type { AcquiredFrame, Frame, RouteFrame } from "../protocol/frames";
import { frames } from "../session/store";
import { AcquisitionModal } from "../ui/acquisition";
import { acquisitionQueue } from "./acquisitionQueue";

/**
 * acquired 帧的会话级宿主 —— 一帧一扇居中的「获得物品」提示。
 *
 * 消费方式与 shell/DetailBridge.tsx 一致：只认 store.last（刚到的这一帧），**不读 latest** ——
 * latest 是永久归档，用它做依赖会让历史获取在每次重挂载 / 后续任意帧刷新时重放。
 * 模块级 consumed 按对象身份记住已经消费过的那一帧；挂载时不做初始 consume，
 * 所以 StrictMode 的二次挂载、屏幕切换都不会补弹旧帧。
 *
 * 队列与渲染分开：战斗进行中（route.running）只入队不渲染，回到星图（running=false）才弹队首，
 * 确认 / Esc 出队后下一批接着弹。这套提示不进 overlay 浮窗栈，也不把主视图设 inert ——
 * notice / 浮窗照常工作，两层各有各的 Esc（见 ui/acquisition.tsx 的守卫）。
 */
let consumed: Frame | null = null;

/**
 * 战斗锁：只认最新 route 帧的 running；没有 route 帧（连接中 / 首页）按「不在战斗中」处理。
 * latest 的键是宽松的 FrameEvent（含 string 索引），取具体帧类型要像 DetailBridge 那样断言一次。
 */
const runningSnapshot = () => (frames.getSnapshot().latest.route as RouteFrame | undefined)?.running === true;

export function AcquisitionBridge() {
  const { queue } = useSyncExternalStore(
    acquisitionQueue.subscribe,
    acquisitionQueue.getSnapshot,
    acquisitionQueue.getSnapshot,
  );
  const running = useSyncExternalStore(frames.subscribe, runningSnapshot, runningSnapshot);

  useEffect(() => {
    const consume = () => {
      const { last } = frames.getSnapshot();
      // frames.reset()：会话重开 / 掉线（session/client.tsx:49、:63）。队列与 consumed 一起清，
      // 上一局的获取不会在新会话里重放。
      if (!last) {
        consumed = null;
        acquisitionQueue.reset();
        return;
      }
      if (last.event !== "acquired" || last === consumed) return;
      consumed = last;
      acquisitionQueue.enqueue(last as AcquiredFrame);
    };
    const unsubscribe = frames.subscribe(consume);
    return () => {
      unsubscribe();
    };
  }, []);

  const confirm = useCallback(() => acquisitionQueue.confirm(), []);

  const head = queue[0];
  // 战斗中只排队；队列空了自然什么都不画。
  if (!head || running) return null;

  const remaining = queue.length - 1;
  const meta = [head.source ?? "本次获取", remaining > 0 ? `还剩 ${remaining} 批` : null]
    .filter(Boolean)
    .join(" · ");
  const hint = remaining > 0 ? `确认后继续下一批（还剩 ${remaining} 批）` : "已计入本次旅程";

  return (
    // key 用 batch：换批时重新挂载，卡片入场动效跟着重播，不会让人以为还是上一窗。
    <AcquisitionModal key={head.batch} entries={head.items} meta={meta} hint={hint} onConfirm={confirm} />
  );
}
