import { Dialog, DialogBody, DialogContent, DialogSurface, makeStyles, mergeClasses } from "@fluentui/react-components";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { motion } from "./anim";
import { HudFrame, HudProvider } from "./hud";

/**
 * 浮窗栈 —— 照 OverlayPanel.cs（BridgeWindow 的嵌套类）。
 *
 * - Show()（OverlayPanel.cs:27-37）：记 previous 焦点 → 栈顶切到 ConcurrencyMode 语义的「上一扇隐藏、主视图禁用」
 *   → 新浮窗入栈 → 焦点移到浮窗内的第一个可聚焦元素。
 * - Close()（OverlayPanel.cs:38-46）：出栈 → 栈顶重新可见 → 栈空才放开主视图 → 触发 Closed → 还原焦点到 previous。
 * - Esc 关栈顶（OverlayPanel.cs:65-70 OnKeyDown）：按钮处理都在这里挂一个 document 监听；
 *   栈顶自己吃掉 Esc（stopPropagation），所以主窗口的「Esc 打开菜单」不会被同一次按键触发。
 * - 尺寸：OverlayPanel.cs:17-18 —— MaxWidth/MaxHeight 由调用方给，Margin 18。
 * - 皮肤：每扇浮窗都是 src/ui/hud 的 HudFrame（斜切毛玻璃 + 主题色标题），整组浮窗包在一个 HudProvider 里。
 * - 过渡：进场与离场都是 Fluent Dialog 自带的动效（面板缩放 + 遮罩淡入淡出）。栈是立刻出栈的
 *   （Esc 语义不变），关掉的那扇只是多挂 LEAVE_MS 让离场播完；动画关掉时立即卸载。
 */

/** Fluent 的离场动效（durationGentle）播完才卸载。 */
const LEAVE_MS = 320;

export interface OverlayEntry {
  id: string;
  title: string;
  render: (handle: OverlayHandle) => ReactNode;
  /** OverlayPanel.cs:17-18 的构造参数 */
  width?: number;
  height?: number;
  /** 固定选择窗的可用空间，让列表独立滚动，底部操作始终可见。 */
  picker?: boolean;
  /** ContentControl.DataContext —— ShowNotice 用它去重同一句提示（OverlayPanel.cs:60-61）。 */
  payload?: string;
  /** 自带外框的浮窗（ESC 菜单的 HudMenu）：不套 HudFrame，正文就是整扇浮窗。 */
  bare?: boolean;
  onClose?: () => void;
  canDismiss?: () => boolean;
}

export interface OverlayHandle {
  close(): void;
  /** OverlayPanel.cs:38 的 Closed 事件 */
  onClosed?: () => void;
}

interface OverlayState {
  stack: OverlayEntry[];
}

let state: OverlayState = { stack: [] };
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

/** 每个浮窗打开前的焦点（OverlayPanel.cs:28 previous=Keyboard.FocusedElement）。 */
const previousFocus = new Map<string, HTMLElement | null>();
let seq = 0;
/** 同一轮渲染里还挂着的浮窗：Close() 时它们还没拿到 handle，Closed 只能等它们卸载时发。 */
let pendingClosed = Promise.resolve();
const notifyClosed: (() => void)[] = [];

/** OverlayPanel.cs:33 / :41 —— shell.MainViews.IsEnabled ⇔ 主视图 inert（App.tsx 的主视图容器带 data-main）。 */
function setMainInert(inert: boolean) {
  document.querySelector("[data-main]")?.toggleAttribute("inert", inert);
}

/**
 * OverlayPanel.cs:62-63 —— Esc 在主窗口层裁决：栈非空就关栈顶并吃掉这次按键。
 * 捕获阶段挂，才先于各屏幕在 window 上挂的 Escape（它们都是判了浮窗栈深才不抢的）。
 * 自动重复的 Esc 不算「再按一次」：没有浮窗时第一下开了菜单，按住不放的第二下重复事件
 * 会把它立刻关掉，看起来就是「菜单打不开」。
 */
document.addEventListener(
  "keydown",
  (e) => {
    if (e.key !== "Escape" || e.defaultPrevented || e.repeat || state.stack.length === 0) return;
    e.preventDefault();
    e.stopPropagation();
    if (state.stack.at(-1)?.canDismiss?.() !== false) overlay.close();
  },
  true,
);

/**
 * 焦点还原（OverlayPanel.cs:45）：只认还看得见的元素；恢复不成就往上找。
 * WPF 那扇浮窗只关显示、节点还在 DOM 里，可能连同主视图一起落在 inert 里。
 */
function restoreFocus(el: HTMLElement | null) {
  for (let hop = 0; el && el.isConnected && hop < 4; hop++) {
    el.focus();
    if (document.activeElement === el) return;
    el = el.parentElement;
  }
}

export const overlay = {
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot(): OverlayState {
    return state;
  },

  /** OverlayPanel.Show() */
  push(entry: Omit<OverlayEntry, "id"> & { id?: string }): string {
    const id = entry.id ?? `overlay-${++seq}`;
    // 焦点在 <body> 上时记 null —— body.focus() 不会成功，记了等于丢失焦点且无提示
    const active = document.activeElement;
    previousFocus.set(id, active instanceof HTMLElement && active !== document.body ? active : null);
    state = { stack: [...state.stack, { ...entry, id }] };
    setMainInert(true); // OverlayPanel.cs:33
    emit();
    return id;
  },

  /** OverlayPanel.Close() —— 只关指定那扇；不在栈顶也能关（WPF 版同样允许）。 */
  close(id?: string) {
    const target = id ?? state.stack.at(-1)?.id;
    if (!target) return;
    const removed = state.stack.find((e) => e.id === target);
    if (!removed) return;
    // 不原地改数组：宿主靠「上一份栈」认出刚被关掉的那扇，原地 splice 会把它一起改掉。
    state = { stack: state.stack.filter((e) => e.id !== target) };
    emit();
    // OverlayPanel.cs:41 —— 栈空才解锁主视图
    if (state.stack.length === 0) setMainInert(false);
    // OverlayPanel.cs:44-45 —— 先发 Closed，再还原焦点；这次 close 时还没人拿到 handle，顺延到卸载之后
    pendingClosed.then(() => {
      const el = previousFocus.get(target);
      previousFocus.delete(target);
      restoreFocus(el && !el.closest("[inert]") ? el : null);
    });
    removed.onClose?.();
  },

  /** Esc：只关栈顶（OverlayPanel.cs:62-63）。 */
  closeTop() {
    overlay.close(state.stack.at(-1)?.id);
  },

  /** ShowNotice 的去重：栈顶同一句就不再弹（OverlayPanel.cs:60-61）。 */
  topPayload(): string | undefined {
    return state.stack.at(-1)?.payload;
  },

  get size() {
    return state.stack.length;
  },
};

const useStyles = makeStyles({
  /** OverlayPanel.cs:16-18 —— MaxWidth/MaxHeight 由调用方给，Margin 18：36px 上限 + auto 外边距（水平居中）。
      底色、斜切与投影都由 HudFrame 给，这里保持透明、不裁剪。 */
  surface: {
    // 固定定位 + 四边贴齐 + auto 外边距 = 在视口里居中（WPF 的 ToolWindow 是 CenterOwner）
    position: "fixed",
    inset: 0,
    display: "flex",
    flexDirection: "column",
    maxWidth: "calc(100vw - 36px)",
    maxHeight: "calc(100vh - 36px)",
    // DialogSurface 默认被拉成满高；基线的浮窗按内容收高（只受 MaxHeight 约束）
    width: "fit-content",
    height: "fit-content",
    margin: "auto",
    padding: 0,
    border: "none",
    borderRadius: 0,
    background: "transparent",
    boxShadow: "none",
    color: "var(--ss-window-fg)",
  },
  /** 栈顶那扇才收点击：下层留着 Dialog 自身的焦点陷阱，Tab 不会跳进看不见的浮窗 */
  top: { zIndex: 1 },
  pickerBody: {
    display: "flex", flexDirection: "column", flex: 1, minHeight: 0, minWidth: 0,
    "& .ss-hud-frame__body": { display: "flex", flexDirection: "column" },
  },
  /** DialogContent 的默认内边距要去掉，浮窗自己的内边距在 HudFrame 里 */
  content: { padding: "0", margin: "0", display: "flex", flexDirection: "column", flex: 1, minHeight: 0 },
});

/**
 * 浮窗宿主：挂在 App 最外层一次即可。
 * 栈里只有栈顶可见（OverlayPanel.cs:30/:39 的 Visibility），下层用 visibility:hidden 藏起来；
 * 每扇都是 <Dialog open>，只有栈顶吃点击（base.css 的 .ss-overlay-top），Tab 不跑到下层去。
 * 主视图（App.tsx 的 [data-main]）在栈非空时 inert（OverlayPanel.cs:33/:41）。
 */
export function OverlayHost() {
  const { stack } = useSyncExternalStore(overlay.subscribe, overlay.getSnapshot, overlay.getSnapshot);
  const [mount, setMount] = useState<HTMLDivElement | null>(null);
  /**
   * 刚被关掉的栈顶：留它把离场动效播完（同一实例，不重新挂载）。
   * 放在 ref 里、渲染时推导而不是 setState：栈一变就重渲染（useSyncExternalStore），渲染期 setState 会丢。
   * 离场那扇和栈里的拼成**同一个数组**按 key 渲染，React 才认得是同一扇、只改属性。
   */
  const leaving = useRef<OverlayEntry[]>([]);
  const prev = useRef(stack);
  const [, bump] = useState(0);
  if (prev.current !== stack) {
    const top = prev.current.at(-1);
    prev.current = stack;
    if (top && !stack.some((e) => e.id === top.id)) leaving.current = [...leaving.current, top];
  }
  useEffect(() => {
    if (leaving.current.length === 0) return;
    const timer = window.setTimeout(() => {
      leaving.current = [];
      bump((n) => n + 1);
    }, LEAVE_MS);
    return () => window.clearTimeout(timer);
  }, [stack]);
  if (notifyClosed.length > 0) {
    // 只关显示、不卸载（OverlayPanel.cs:30/:39 是 Visibility），所以 onClosed 要等这里
    const closed = notifyClosed.splice(0);
    pendingClosed = new Promise<void>((done) => queueMicrotask(() => (closed.forEach((fn) => fn()), done())));
  }
  // Tabster（Fluent 模态框的底层）撤掉模态框时，会在 [data-main] 上残留 aria-hidden —— 它和本文件设的 inert 打架。
  // 栈空且没有别的模态框时清掉，否则关过一次浮窗后读屏软件再也看不到主视图。
  useEffect(() => {
    if (stack.length > 0 || document.querySelector('[aria-modal="true"]')) return;
    document.querySelector("[data-main]")?.removeAttribute("aria-hidden");
  }, [stack, leaving.current.length]);
  return (
    <HudProvider>
      {/* Fluent 的 Dialog 默认挂到 body；指到这个节点上，浮窗才落在 HUD Provider 的样式范围内 */}
      <div ref={setMount} />
      {[
        ...stack.map((entry, i) => <OverlaySurface key={entry.id} entry={entry} top={i === stack.length - 1} mountNode={mount} />),
        ...leaving.current.map((entry) => <OverlaySurface key={entry.id} entry={entry} leaving mountNode={mount} />),
      ]}
    </HudProvider>
  );
}

function OverlaySurface({
  entry,
  top = false,
  leaving = false,
  mountNode,
}: {
  entry: OverlayEntry;
  top?: boolean;
  leaving?: boolean;
  mountNode: HTMLElement | null;
}) {
  const s = useStyles();
  const onClosed = useRef<(() => void) | undefined>(undefined);
  const handle: OverlayHandle = {
    close: () => overlay.close(entry.id),
    get onClosed() {
      return onClosed.current;
    },
    /** 先给 onClosed，再关 —— close() 那一刻就有人收得到 */
    set onClosed(value) {
      onClosed.current = value;
      notifyClosed.push(() => value?.());
    },
  };
  const animated = motion.enabled;
  /** 离场的那扇不再吃按键：否则关窗后 320ms 内再按 Esc 会被它吞掉，菜单打不开。 */
  const inert = useCallback((el: HTMLElement | null) => {
    if (el) el.inert = true;
  }, []);
  if (leaving && !animated) return null;
  return (
    // 离场期间改成非模态：焦点陷阱与遮罩的 inert 立刻撤掉（栈已空，主视图要马上能用），遮罩自己照常淡出。
    <Dialog
      open={!leaving}
      modalType={leaving ? "non-modal" : "modal"}
      surfaceMotion={animated ? undefined : null}
    >
      <DialogSurface
        ref={leaving ? inert : undefined}
        backdrop={{ className: "ss-overlay-backdrop" }}
        backdropMotion={animated ? undefined : null}
        mountNode={mountNode ?? undefined}
        className={mergeClasses(s.surface, top && s.top, leaving && "ss-overlay-leaving")}
        // OverlayPanel.cs:30/:39 —— 非栈顶 Visibility=Collapsed。要占位的是关掉之后才会换一个新的栈顶，
        // 所以用 visibility 而不是 display，关了不会整页跳一下。
        // OverlayPanel.cs:16-18 —— width / height 是 MaxWidth / MaxHeight（不是 Width），浮窗按内容收窄
        style={{
          maxWidth: entry.width && `min(${entry.width}px, 100vw - 36px)`,
          maxHeight: entry.height && `min(${entry.height}px, 100vh - 36px)`,
          width: entry.picker ? entry.width : undefined,
          height: entry.picker ? entry.height : undefined,
          visibility: top || leaving ? undefined : "hidden",
        }}
        aria-label={entry.title}
      >
        <DialogBody className={entry.picker ? s.pickerBody : undefined}>
          <DialogContent className={s.content}>
            {entry.bare ? entry.render(handle) : <HudFrame title={entry.title}>{entry.render(handle)}</HudFrame>}
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
