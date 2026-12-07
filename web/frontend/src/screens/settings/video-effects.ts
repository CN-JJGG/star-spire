/**
 * 帧率上限：Kivy 把它写进 Config(graphics/maxfps)，并直接改 Clock._max_fps（slay_display.py:114-115），
 * 也就是给整个启动器的帧时钟设上限 —— 定时回调与重绘都跟着降频，不是只记进配置文件。
 * 浏览器没有可写的帧时钟，但每一帧的回调都从同一个入口进来：requestAnimationFrame。
 * 这里照同样方式，把全页的 rAF 回调合并成「按 1000/fps 的节拍放行，早到的留到下一帧」。
 *
 * 浏览器侧绕不开的两条（与设置页「以上设置仅影响启动器」的说明一致）：
 * - CSS 动画与过渡由合成器驱动，不经过 rAF，不受它约束；
 * - rAF 永远超不过屏幕刷新率，所以 ≥ 刷新率的档位没有可见差异（60Hz 屏上只有 30 生效）。
 *
 * 生效方式：在入口处按副作用 import 一次（main.tsx 或 App.tsx）。
 */
import { SETTINGS_EVENT, load } from "./types";

const nativeRequest = window.requestAnimationFrame.bind(window);
const nativeCancel = window.cancelAnimationFrame.bind(window);

let interval = 1000 / load().fps; // 两批之间最短间隔（毫秒）
let deadline = 0;                // 下一批最早可以放行的时间点
let frame = 0;                   // 正在等的那个原生帧
let nextId = 1;
let pending: { id: number; run: FrameRequestCallback }[] = [];

/**
 * 下一批的时间点按固定步长往前推，而不是拿这次的实际帧时间重算：
 * 144Hz 屏上选 60，步长正好落在两帧之间，靠它才会在 2/3 帧之间交替、正好落在 60fps；
 * 直接比「距上次 ≥ 间隔」在同一个屏上只会一路掉到 48fps。放行永远不早于 deadline，所以上限不会被超过。
 * 落后太多（后台标签页）就以 now 重新起算，不补帧、不爆发。
 */
const nextDeadline = (previous: number, now: number, gap: number) => Math.max(previous + gap, now);

if (import.meta.env.DEV) {
  console.assert(nextDeadline(0, 10, 33) === 33 && nextDeadline(100, 10, 33) === 133, "frame deadline");
}

function reschedule() {
  if (!frame) frame = nativeRequest(flush);
}

function flush(now: number) {
  frame = 0;
  if (now < deadline) {
    reschedule(); // 还没到点：留到下一帧再判
    return;
  }
  deadline = nextDeadline(deadline, now, interval);
  const batch = pending;
  pending = [];
  for (const entry of batch) {
    // 原生 rAF 一次一个回调，批起来之后一个抛错会吃掉同批剩下的；转交给 reportError 保持别的还跑。
    try {
      entry.run(now);
    } catch (error) {
      window.reportError(error);
    }
  }
}

window.requestAnimationFrame = (callback: FrameRequestCallback): number => {
  const id = nextId++;
  pending.push({ id, run: callback });
  reschedule();
  return id;
};

window.cancelAnimationFrame = (id: number): void => {
  const before = pending.length;
  pending = pending.filter((entry) => entry.id !== id);
  if (pending.length === before) nativeCancel(id); // 装上来之前拿到的原生句柄
};

// 设置页「应用」后广播；Kivy 也是 apply() 那一刻才改（slay_display.py:114）。
window.addEventListener(SETTINGS_EVENT, () => {
  interval = 1000 / load().fps;
});
