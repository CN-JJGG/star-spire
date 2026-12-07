import {
  shorthands,
  makeStyles,
  mergeClasses,
  Slider,
  Textarea,
  Tooltip,
  type TextareaProps,
  type TooltipProps,
} from "@fluentui/react-components";
import { isValidElement, useEffect, useRef, useState, type ReactNode } from "react";
import { ActionButton, type ActionProps } from "./actions";
import { CommandSkin } from "./Skin";

/* BridgeWindow.xaml:46 Caption —— Foreground #A8C8DA · Margin 0,6,0,6 */

const useCaption = makeStyles({
  root: { display: "block", color: "var(--ss-caption-fg)", margin: "6px 0" },
});

/** BridgeWindow.xaml:46 —— 小标题 / 说明文字。 */
export function Caption({ children, className }: { children?: ReactNode; className?: string }) {
  const s = useCaption();
  return <span className={mergeClasses(s.root, className)}>{children}</span>;
}

/* BridgeWindow.xaml:47 Strip —— 横向列表容器 */

const useStrip = makeStyles({
  root: {
    display: "flex",
    flexWrap: "wrap",
    alignContent: "flex-start",
    gap: "0 2px",
    background: "transparent",
    border: "none",
    margin: 0,
    padding: 0,
    listStyle: "none",
  },
  horizontal: { flexWrap: "nowrap", alignItems: "center", gap: "0 4px" },
});

/** BridgeWindow.xaml:47 —— 一组小格（支援栏 / 遗物栏 / 装备条）。 */
export function Strip({
  children,
  horizontal = false,
  className,
}: {
  children?: ReactNode;
  horizontal?: boolean;
  className?: string;
}) {
  const s = useStrip();
  return <div role="listbox" className={mergeClasses(s.root, horizontal && s.horizontal, className)}>{children}</div>;
}

/* BridgeWindow.xaml:48 Tile —— 列表格 */

const useTile = makeStyles({
  root: {
    /** Margin 0,1,7,1 · Cursor Hand · Foreground #D6E8F5 · Background #07111B · 1px Rim #375065 */
    position: "relative",
    display: "flex",
    alignItems: "center",
    margin: "1px 7px 1px 0",
    background: "var(--ss-tile-bg)",
    color: "var(--ss-tile-fg)",
    ...shorthands.border("1px", "solid", "var(--ss-tile-rim)"),
    overflow: "hidden",
    cursor: "pointer",
    padding: 0,
    borderRadius: 0,
    textAlign: "left",
  },
  hover: { ...shorthands.borderColor("var(--ss-tile-rim-hover)") },
  focus: { ...shorthands.borderWidth("2px") },
  selected: { ...shorthands.borderColor("var(--ss-tile-rim-selected)"), color: "var(--ss-tile-fg-selected)" },
  /** Indicator：Height 3 · Bottom · #55C8FF */
  indicator: { position: "absolute", left: 0, right: 0, bottom: 0, height: "3px", background: "var(--ss-tile-indicator)" },
});

/** BridgeWindow.xaml:48 —— 选项卡式列表格。 */
export function Tile({ selected, ...props }: ActionProps & { selected?: boolean }) {
  const s = useTile();
  return (
    <ActionButton {...props} skin={null} className={mergeClasses(s.root, props.className)}>
      {props.children}
      {selected && <span className={s.indicator} />}
    </ActionButton>
  );
}

/* BridgeWindow.xaml:46 ShelfScroll / CatalogPan —— 拖拽滚动容器（Market.cs:24-66 的 Shelf* 处理） */

const useShelf = makeStyles({
  root: { position: "relative", overflow: "hidden", scrollbarWidth: "none", userSelect: "none", cursor: "grab" },
  horizontal: { whiteSpace: "nowrap" },
  vertical: { scrollbarWidth: "none" },
  dragging: { cursor: "grabbing", scrollBehavior: "auto" },
  track: { display: "inline-flex", gap: "0 8px", alignItems: "center" },
});

/**
 * BridgeWindow.xaml:46 —— 横向拖拽滚动（鼠标按住拖动、滚轮横向）。纵向变体 = CatalogPan。
 * Market.cs:24-66 的行为：按下记原点、移动超过系统拖拽阈值才进入拖拽、滚轮转成横向。
 */
export function ShelfScroll({
  children,
  orientation = "horizontal",
  className,
}: {
  children?: ReactNode;
  orientation?: "horizontal" | "vertical";
  className?: string;
}) {
  const s = useShelf();
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<{ start: number; origin: number; active: boolean } | null>(null);
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (orientation === "horizontal") {
        el.scrollLeft += e.deltaY || e.deltaX;
        e.preventDefault();
      }
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [orientation]);
  const pos = (e: React.PointerEvent) => (orientation === "horizontal" ? e.clientX : e.clientY);
  return (
    <div
      ref={ref}
      className={mergeClasses(s.root, orientation === "horizontal" ? s.horizontal : s.vertical, dragging && s.dragging, className)}
      style={{ overflowX: orientation === "horizontal" ? "auto" : "hidden", overflowY: orientation === "vertical" ? "auto" : "hidden" }}
      onPointerDown={(e) => {
        const el = ref.current!;
        drag.current = { start: pos(e), origin: orientation === "horizontal" ? el.scrollLeft : el.scrollTop, active: false };
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        const el = ref.current;
        if (!d || !el || e.buttons !== 1) return;
        const delta = pos(e) - d.start;
        if (!d.active) {
          // RouteChart.cs:69 的同一条：先过系统拖拽阈值再进入拖拽
          if (Math.abs(delta) < 4) return;
          d.active = true;
          setDragging(true);
        }
        if (orientation === "horizontal") el.scrollLeft = d.origin - delta;
        else el.scrollTop = d.origin - delta;
      }}
      onPointerUp={() => {
        drag.current = null;
        setDragging(false);
      }}
      onPointerLeave={() => {
        drag.current = null;
        setDragging(false);
      }}
    >
      <div className={s.track} style={{ flexDirection: orientation === "horizontal" ? "row" : "column" }}>{children}</div>
    </div>
  );
}

/** BridgeWindow.xaml:46 —— 纵向变体（CatalogPan）。 */
export function CatalogPan(props: { children?: ReactNode; className?: string }) {
  return <ShelfScroll orientation="vertical" {...props} />;
}

/* BridgeWindow.xaml:3-10 GameTipStyle —— ToolTip */

const useTip = makeStyles({
  /** Foreground #D6EBF5 · FontSize 14 · MaxWidth 390 · Padding 17,12 */
  content: {
    position: "relative",
    padding: "var(--ss-tooltip-padding)",
    color: "var(--ss-tooltip-fg)",
    fontSize: "var(--ss-tooltip-font-size)",
    fontFamily: "var(--ss-font)",
    maxWidth: "var(--ss-tooltip-max-width)",
    whiteSpace: "normal",
    background: "transparent",
    border: "none",
  },
});

/**
 * BridgeWindow.xaml:3-10 —— 全站唯一的 ToolTip。
 * 皮肤由 BridgeWindow.xaml.cs:20 的 GameTipFrame 决定（tooltip-lobby / tooltip-terran / …），
 * 不传就按阵营走；Fluent 负责挂载、定位、无障碍。
 */
export function GameTooltip({
  frame = "tooltip-lobby",
  content,
  children,
  relationship = "description",
  positioning,
  withArrow,
}: {
  frame?: string;
  /** Fluent 的 Tooltip content 只收单个元素 */
  // 源码各处 ToolTip 的 Content 既可能是 TextBlock(string) 也可能是面板，宽到 ReactNode（WPF 的 ToolTip.Content 就是 object）
  content: ReactNode;
  /** 源码里的 ToolTip 常挂在纯文本上，所以收 ReactNode；渲染时是元素就原样，不是就包一层 span */
  children: ReactNode;
  /** Fluent 要求显式声明语义关系；默认「描述」，按钮类提示可用 label。 */
  relationship?: TooltipProps["relationship"];
  positioning?: TooltipProps["positioning"];
  withArrow?: boolean;
}) {
  const s = useTip();
  return (
    <Tooltip
      relationship={relationship}
      positioning={positioning}
      withArrow={withArrow}
      content={
        <div className={s.content}>
          <CommandSkin state={frame} />
          <span style={{ position: "relative" }}>{content}</span>
        </div>
      }
    >
      {/* Fluent 的 trigger 必须是单个元素；源码里 tooltip 常挂在纯文本上（RouteNode.cs:11 之类），
          非元素包一层 span，避免每个调用点自己包。 */}
      {isValidElement(children) ? children : <span>{children}</span>}
    </Tooltip>
  );
}

/* BridgeWindow.xaml:44 / 45 —— TextBox / CheckBox 的默认外观由 Fluent 承担，这里只统一字号 */

/** BridgeWindow.xaml:314-341 面板容器：RowSpan=2 + Margin 0,54,0,0，让出 54 顶栏。 */
const usePanel = makeStyles({
  root: { position: "absolute", inset: 0, top: "var(--ss-panel-offset)", background: "var(--ss-main-bg)", overflow: "auto" },
});

export function PanelFrame({ children, className }: { children?: ReactNode; className?: string }) {
  const s = usePanel();
  return <div className={mergeClasses(s.root, className)}>{children}</div>;
}

export type { TextareaProps };
export { Slider, Textarea };