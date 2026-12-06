/**
 * 全局"拖拽平移" + 滚动边缘渐隐。
 *
 * 拖：按住左键拖动任何可滚动容器即可移动内容（触屏保留原生手感）；滚动条一律隐藏（styles/base.css）。
 * 为什么做成全局：待迁移的屏由不同人/代理维护，在 `App` 装一次，任何新加的 overflow 容器自动获得同样手感。
 * 细节：
 * - 拖过 4px 才吞掉紧随其后的 click，避免"想拖地图却点了节点"；
 * - 越过阈值才 setPointerCapture：普通点击的 click 目标不变（捕获后 click 会落到容器上），
 *   捕获又保证拖到窗口外松手仍能收到 pointerup；lostpointercapture / blur / dragstart 兜底收尾。
 * - 输入框、文本域、<select> 上按下是操作控件，不拖画布。
 *
 * 提示：滚动条没了就看不见"下面还有内容"。这里按 scrollTop 给容器挂
 * .is-scrollable-top / .is-scrollable-bottom，渐隐样式在 pan.css（纯 CSS，不插节点）。
 */
import "./pan.css";

const DRAG_THRESHOLD = 4;
/** 按下这些控件是"操作控件"，不是"拖画布"。 */
const NO_PAN = "input, textarea, select, option, [contenteditable]:not([contenteditable='false'])";

function scrollable(node: Element | null): HTMLElement | null {
  for (let el = node as HTMLElement | null; el && el !== document.body; el = el.parentElement) {
    const style = getComputedStyle(el);
    const canY = /auto|scroll/.test(style.overflowY) && el.scrollHeight > el.clientHeight + 1;
    const canX = /auto|scroll/.test(style.overflowX) && el.scrollWidth > el.clientWidth + 1;
    if (canY || canX) return el;
  }
  return null;
}

/** 内容在某个方向上被裁掉时挂上对应的类；两个方向都到头的容器不该留任何渐隐。 */
function paintHints(el: HTMLElement) {
  const max = el.scrollHeight - el.clientHeight;
  el.classList.toggle("is-scrollable-top", max > 1 && el.scrollTop > 1);
  el.classList.toggle("is-scrollable-bottom", max > 1 && el.scrollTop < max - 1);
}

/** 整页扫一遍：屏幕切换 / 换页后哪个容器还能滚是变了，不能只记装那一刻。 */
function refreshHints() {
  const all = document.getElementsByTagName("*");
  for (let i = 0; i < all.length; i += 1) {
    const el = all[i] as HTMLElement;
    const hinted = el.classList.contains("is-scrollable-top") || el.classList.contains("is-scrollable-bottom");
    // 先比高度（一次布局，之后走缓存），只有超出的才查 computed style。
    if (!hinted && el.scrollHeight <= el.clientHeight + 1) continue;
    if (hinted || /auto|scroll/.test(getComputedStyle(el).overflowY)) paintHints(el);
  }
}

function swallowNextClick() {
  // 拖完那一下的 click 不该落到节点/按钮上。
  const swallow = (ev: MouseEvent) => { ev.stopPropagation(); ev.preventDefault(); };
  window.addEventListener("click", swallow, { capture: true, once: true });
  setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 0);
}

export function installDragPan(): () => void {
  let target: HTMLElement | null = null;
  let pointerId = -1;
  let startX = 0;
  let startY = 0;
  let originLeft = 0;
  let originTop = 0;
  let moved = false;

  const finish = () => {
    if (!target) return;
    const el = target;
    const id = pointerId;
    // 先清状态：下面 releasePointerCapture 会同步触发 lostpointercapture，回到这里应当空转。
    target = null;
    pointerId = -1;
    el.classList.remove("is-panning");
    document.body.style.cursor = "";
    if (el.hasPointerCapture(id)) el.releasePointerCapture(id);
    if (moved) swallowNextClick();
    moved = false;
  };

  const onDown = (e: PointerEvent) => {
    if (e.button !== 0 || e.pointerType === "touch") return;
    const from = e.target as Element | null;
    if (from?.closest?.(NO_PAN)) return;
    const el = scrollable(from);
    if (!el) return;
    target = el;
    pointerId = e.pointerId;
    startX = e.clientX;
    startY = e.clientY;
    originLeft = el.scrollLeft;
    originTop = el.scrollTop;
    moved = false;
    paintHints(el);
  };

  const onMove = (e: PointerEvent) => {
    if (!target || e.pointerId !== pointerId) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (!moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
    if (!moved) {
      moved = true;
      try { target.setPointerCapture(pointerId); } catch { /* 指针已失效，交给 pointerup/cancel */ }
      target.classList.add("is-panning");
      document.body.style.cursor = "grabbing";
    }
    target.scrollLeft = originLeft - dx;
    target.scrollTop = originTop - dy;
    e.preventDefault();
  };

  const onScroll = (e: Event) => {
    if (e.target instanceof HTMLElement) paintHints(e.target);
  };

  let frame = 0;
  const schedule = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => { frame = 0; refreshHints(); });
  };

  const observer = new MutationObserver(schedule);
  observer.observe(document.body, { childList: true, subtree: true });

  window.addEventListener("pointerdown", onDown, true);
  window.addEventListener("pointermove", onMove, { passive: false });
  window.addEventListener("pointerup", finish, true);
  window.addEventListener("pointercancel", finish, true);
  window.addEventListener("lostpointercapture", finish, true);
  window.addEventListener("dragstart", finish, true);
  window.addEventListener("blur", finish);
  window.addEventListener("scroll", onScroll, true);
  window.addEventListener("resize", schedule);
  schedule();

  return () => {
    if (frame) cancelAnimationFrame(frame);
    observer.disconnect();
    window.removeEventListener("pointerdown", onDown, true);
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", finish, true);
    window.removeEventListener("pointercancel", finish, true);
    window.removeEventListener("lostpointercapture", finish, true);
    window.removeEventListener("dragstart", finish, true);
    window.removeEventListener("blur", finish);
    window.removeEventListener("scroll", onScroll, true);
    window.removeEventListener("resize", schedule);
    finish();
    for (const el of document.querySelectorAll(".is-scrollable-top, .is-scrollable-bottom")) {
      el.classList.remove("is-scrollable-top", "is-scrollable-bottom");
    }
  };
}
