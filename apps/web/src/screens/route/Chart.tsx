import { makeStyles } from "@fluentui/react-components";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { AssetImage, BattleOverlay, ChartSectorTabs, ChartZoomBar, HudButton, HudProvider, Meter, overlay } from "../../ui";
import { HudInput } from "../../ui/hud";
import { useSession } from "../../session/client";
import { useLatest } from "../../session/store";
import type { Action } from "../../protocol/actions";
import type { RouteFrame } from "../../protocol/frames";
import { accentOf } from "../setup/data";
import { useDisplay } from "../settings/display";
import { CenterOffset, LayerPitch, NodeDiameter, NodeWidth, buildChart, routeIcon, type Model } from "./layout";
import { RouteNode } from "./Node";

/**
 * RouteChart.cs —— 星图视口：节点定位、连线、缩放、拖拽平移、扇区切换。
 * 定位与连线几何在 layout.ts（纯函数，可单测）；节点在 Node.tsx（RouteNode.cs）。
 *
 * 连线是纯图形（SVG <path>，PORT-CONTRACT 允许），交互一律走 src/ui 的控件：
 * 节点 = StarNode、扇区 = ChartSectorTabs、缩放台 = ChartZoomBar、开发者按钮 = HudButton。
 * 整张图包在 HUD Provider 里，主题色取本局指挥官的强调色。
 */
export { CenterOffset, NodeDiameter, NodeWidth } from "./layout";
export { chartSize } from "./layout";
export { routeIcon } from "./layout";

/** RouteChart.cs:49 —— ScaleTransform 钳位 .05 … 1.5 */
const MIN_SCALE = 0.05;
const MAX_SCALE = 1.5;

/** RouteChart.cs:71-79 —— 扇区背景（act 2/3/4 → slay_assets/commanders/<file>.png，经 OfficerImage 取图） */
const SECTOR_BACKDROP: Record<number, string> = {
  2: "assets/commanders/background_swarm.png",
  3: "assets/commanders/background_void.png",
  4: "assets/commanders/background_nebula.png",
};

const useStyles = makeStyles({
  /** xaml:91 —— 视口 Grid Background #040C18 + ClipToBounds */
  viewport: { position: "relative", flex: 1, minHeight: "0", background: "#040c18", overflow: "hidden" },
  dragging: { cursor: "grabbing" },
  /**
   * xaml:92-95 —— 三层背景图 + 渐变罩；都不吃指针。
   * 宽高必须给 100%：AssetImage 是替换元素，只给 inset 会按原图尺寸摆，窗口比图宽时右侧露底。
   */
  layer: { position: "absolute", inset: "0", width: "100%", height: "100%", pointerEvents: "none", border: "none", background: "transparent" },
  scroller: { position: "absolute", inset: "0", overflow: "auto", scrollbarWidth: "none" },
  /**
   * 视口内容层：在流内撑出 width×height 交给 scroller 滚（xaml:96 的 Canvas）。
   * 不用 position:absolute —— 脱离流后父级算不出高度，滚动原点与横向居中一起失效。
   */
  content: { position: "relative" },
  /** xaml:96 —— Canvas 的 ScaleTransform（LayoutTransform），原点左上 */
  canvas: { position: "absolute", left: "0", top: "0", transformOrigin: "0 0" },
  svg: { position: "absolute", left: "0", top: "0", pointerEvents: "none", overflow: "visible" },
  /** RouteChart.cs:118/196 —— Canvas.SetLeft/SetTop；外边宽高由 RouteNode.cs:41 的 NodeWidth-2+2 撑开（Node.tsx） */
  placed: { position: "absolute" },
  /** xaml:99-104 —— 扇区条：Top · Margin 16,12,16,0 */
  sectorBar: { position: "absolute", left: "16px", top: "12px" },
  /** 开发者按钮（自由选关 / 触发事件）浮在右上 */
  devButtons: { position: "absolute", right: "16px", top: "12px", display: "flex", gap: "6px" },
  /** xaml:108-114 —— 缩放台：Bottom/Right · Margin 0,0,16,14 */
  zoomBar: { position: "absolute", right: "16px", bottom: "14px" },
});

function LaunchOverlay({ running }: { running: boolean }) {
  const status = useLatest("launch_status");
  const { send } = useSession();
  if (!status?.stage) return <BattleOverlay running={running} />;
  const token = status.cancelToken;
  const current = status.current;
  const total = status.total;
  const hasProgress = typeof current === "number" && typeof total === "number" && total > 0;
  return (
    <BattleOverlay running={running} title="关卡启动中" text={
      <>
        {status.stage}{status.elapsed ? ` · 已等待 ${status.elapsed} 秒` : ""}
        {token && (status.elapsed ?? 0) >= 15 && <><br />首次准备或更新后可能需要几分钟。</>}
      </>
    }>
      {status.detail && <span className="ck-battle-detail">{status.detail}</span>}
      {hasProgress && (
        <div className="ck-battle-progress">
          <Meter value={current} max={total} label="关卡准备进度" />
        </div>
      )}
      {token && <HudButton tone="action" block={false} onClick={() => send({ action: "cancel_launch", token })}>取消启动</HudButton>}
    </BattleOverlay>
  );
}

export function RouteChart({ frame, onSelect }: { frame: RouteFrame; onSelect: (mission: number, preview: boolean) => void }) {
  const s = useStyles();
  const scroller = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 820, h: 600 });
  const [scale, setScale] = useState(1);
  const [dragging, setDragging] = useState(false);
  const [inspected, setInspected] = useState<number | null>(null);
  /** RouteChart.cs:194 —— 点下去先锁整图，直到下一份 route 帧（RenderRoute）才开，防止连点重投 */
  const [locked, setLocked] = useState(false);
  const scaleRef = useRef(1);
  const focusRef = useRef(0);
  const drag = useRef<{ x: number; y: number; left: number; top: number; active: boolean } | null>(null);
  const dragged = useRef(false);
  const pendingZoom = useRef<{ lx: number; ly: number; cx: number; cy: number } | null>(null);

  const identity = useMemo(
    () => frame.chart.map((node) => node.id).join(",") + "|" + frame.sector + "|" + frame.viewAct,
    [frame.chart, frame.sector, frame.viewAct],
  );
  const model: Model = useMemo(() => buildChart(frame.chart, size.w), [frame.chart, size.w]);
  focusRef.current = model.focusY;

  /** xaml:91 SizeChanged="ChartViewportChanged" → RouteChart.cs:160-164 */
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const read = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    read();
    const observer = new ResizeObserver(read);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  /** RouteChart.cs:170 —— 每份 route 帧重算一次 Chart.IsEnabled；前端对应点上那条一次性锁 */
  useEffect(() => {
    setLocked(false);
  }, [frame]);

  /** RouteChart.cs:216-225 —— 换图时回到 1 倍、横向居中，当前行落在视口 68% 处 */
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    pendingZoom.current = null;
    scaleRef.current = 1;
    setScale(1);
    const frameId = requestAnimationFrame(() => {
      el.scrollLeft = (el.scrollWidth - el.clientWidth) * 0.5;
      el.scrollTop = Math.max(0, focusRef.current - el.clientHeight * 0.68);
    });
    return () => cancelAnimationFrame(frameId);
  }, [identity]);

  /** RouteChart.cs:48-60 ZoomChart —— 以光标为不动点缩放 */
  const zoomAt = useCallback((cx: number, cy: number, delta: number) => {
    const el = scroller.current;
    if (!el) return;
    const current = scaleRef.current;
    const target = Math.min(MAX_SCALE, Math.max(MIN_SCALE, current * Math.pow(1.12, delta / 120)));
    if (Math.abs(current - target) < 0.00001) return;
    const inset = Math.max(0, (el.clientWidth - model.width * current) / 2);
    pendingZoom.current = { lx: (el.scrollLeft + cx - inset) / current, ly: (el.scrollTop + cy) / current, cx, cy };
    scaleRef.current = target;
    setScale(target);
  }, [model.width]);

  useLayoutEffect(() => {
    const el = scroller.current;
    const pending = pendingZoom.current;
    if (!el || !pending) return;
    pendingZoom.current = null;
    el.scrollLeft = pending.lx * scale - pending.cx;
    el.scrollTop = pending.ly * scale - pending.cy;
  }, [scale]);

  /** RouteChart.cs:33-36 ChartWheel */
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    // 高频滚轮每帧只量一次视口、提交一次缩放，保留全部滚动量。
    let raf: number | undefined;
    let x = 0, y = 0, delta = 0;
    const flush = () => {
      raf = undefined;
      const rect = el.getBoundingClientRect();
      zoomAt(x - rect.left, y - rect.top, delta);
      delta = 0;
    };
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      x = event.clientX;
      y = event.clientY;
      const mode = event.deltaMode;
      delta -= event.deltaY * (mode === 1 ? 40 : mode === 2 ? size.h : 1);
      raf ??= requestAnimationFrame(flush);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", onWheel);
      if (raf !== undefined) cancelAnimationFrame(raf);
    };
  }, [zoomAt, identity, size.h]);
  /** RouteChart.cs:152-166 InspectChartPointer —— 按层带与 x 区间找悬停节点 */
  const inspectAt = useCallback(
    (clientX: number, clientY: number) => {
      const el = scroller.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const inset = Math.max(0, (el.clientWidth - model.width * scaleRef.current) / 2);
      const x = (el.scrollLeft + clientX - rect.left - inset) / scaleRef.current;
      const y = (el.scrollTop + clientY - rect.top) / scaleRef.current;
      const index = Math.round((y - 63) / LayerPitch);
      const layer = model.layers[index];
      if (layer) {
        for (const item of layer) {
          if (Math.abs(y - item.y) <= NodeDiameter / 2 && x >= item.x - CenterOffset && x <= item.x + NodeWidth - CenterOffset) {
            setInspected(item.node.id);
            return;
          }
        }
      }
      setInspected(null);
    },
    [model.layers, model.width],
  );

  /** RouteChart.cs:43-48 ChartFocusClick —— 1 倍 + 横向居中 + 当前行落在 62% */
  const focusCurrent = () => {
    const el = scroller.current;
    if (!el) return;
    pendingZoom.current = null;
    scaleRef.current = 1;
    setScale(1);
    requestAnimationFrame(() => {
      el.scrollLeft = (el.scrollWidth - el.clientWidth) * 0.5;
      el.scrollTop = Math.max(0, focusRef.current - el.clientHeight * 0.62);
    });
  };

  // viewAct 可能为 null（帧里没写），直接索引会 TS2538
  const backdrop = frame.viewAct ? SECTOR_BACKDROP[frame.viewAct] : undefined;
  const send = useSession().send;
  const developerBattles = frame.developerBattles ?? [];
  const developerEvents = frame.developerEvents ?? [];
  /** 整张图的主题色 = 本局指挥官的强调色（与底栏同一套） */
  const theme = accentOf(frame.commander);
  // 缩放只改外层尺寸与变换，复用整张图的节点和连线。
  const links = useMemo(() => (
    <ChartLinks model={model} hint={inspected} className={s.svg} showConnections={frame.commander === "mengsk"} />
  ), [model, inspected, s.svg, frame.commander]);
  const placedNodes = useMemo(() => model.nodes.map((item) => (
    <div key={item.node.id} className={s.placed} style={{ left: item.x - CenterOffset, top: item.y - NodeDiameter / 2 - 1, width: NodeWidth }}>
      <RouteNode
        node={item.node}
        icon={routeIcon(item.node.kind, item.node.world)}
        enabled={!locked && !frame.running && (item.node.state === "open" || item.node.preview || item.node.free)}
        onInspect={setInspected}
        onActivate={(id) => {
          if (locked) return;
          setLocked(true);
          onSelect(id, item.node.preview);
        }}
      />
    </div>
  )), [model.nodes, s.placed, locked, frame.running, onSelect]);

  return (
    <HudProvider
      className="ss-chart"
      detail="full"
      style={{
        ["--ss-home-accent" as string]: theme.accent,
        ...(theme.ink ? { ["--ss-home-ink" as string]: theme.ink } : null),
      }}
    >
    <div className={s.viewport}>
      {/* xaml:92-95 —— 背景三层 + 渐变，全部 IsHitTestVisible=False */}
      <AssetImage path="theme/Blizzard/ui_screens_multiplayer_bg_nebula01.png" fit="cover" className={s.layer} style={{ opacity: 0.88 }} />
      <AssetImage path="theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png" fit="cover" className={s.layer} style={{ opacity: 0.27 }} />
      {backdrop && <AssetImage path={backdrop} fit="cover" className={s.layer} style={{ opacity: 0.27 }} />}
      <div
        className={s.layer}
        style={{ background: "linear-gradient(130deg, rgba(5,21,40,0.635) 0%, rgba(7,25,43,0.169) 42%, rgba(8,19,35,0.137) 72%, rgba(3,11,22,0.698) 100%)" }}
      />

      <div
        ref={scroller}
        /** RouteChart.cs:170 —— Chart.IsEnabled 只关 Canvas 的子元素：滚轮 / 拖拽 / 悬停照常可用，节点由 enabled 各自禁用 */
        className={dragging ? s.scroller + " " + s.dragging : s.scroller}
        onPointerDown={(event) => {
          if (event.button !== 0) return;
          const el = scroller.current;
          if (!el) return;
          dragged.current = false;
          drag.current = { x: event.clientX, y: event.clientY, left: el.scrollLeft, top: el.scrollTop, active: false };
        }}
        onPointerMove={(event) => {
          const el = scroller.current;
          if (!el) return;
          const state = drag.current;
          if (event.buttons !== 1 || !state) {
            inspectAt(event.clientX, event.clientY);
            return;
          }
          const dx = event.clientX - state.x;
          const dy = event.clientY - state.y;
          if (!state.active) {
            /** RouteChart.cs:69 —— 先过系统拖拽阈值（MinimumHorizontal/VerticalDragDistance ≈ 4） */
            if (Math.abs(dx) < 4 && Math.abs(dy) < 4) return;
            state.active = true;
            dragged.current = true;
            setDragging(true);
            setInspected(null);
          }
          el.scrollLeft = state.left - dx;
          el.scrollTop = state.top - dy;
        }}
        onPointerUp={() => {
          drag.current = null;
          setDragging(false);
        }}
        onPointerLeave={() => {
          drag.current = null;
          setDragging(false);
          setInspected(null);
        }}
        /** 拖拽结束时吃掉这一次 click，节点不会误触发（WPF 里是 CaptureMouse 的同一目的） */
        onClickCapture={(event) => {
          if (!dragged.current) return;
          dragged.current = false;
          event.stopPropagation();
          event.preventDefault();
        }}
      >
        <div className={s.content} style={{ width: model.width * scale, height: model.height * scale, marginLeft: Math.max(0, (size.w - model.width * scale) / 2) }}>
          <div className={s.canvas} style={{ width: model.width, height: model.height, transform: `scale(${scale})` }}>
            {/* RouteChart.cs:193-205 —— 未走通 / 已走通 / 悬停高亮三层连线，各带一层黑色描边 */}
            {links}
            {placedNodes}
          </div>
        </div>
      </div>

      {/* xaml:98-105 —— 浮动扇区条 */}
      <div className={s.sectorBar}>
        <ChartSectorTabs
          items={frame.sectors.map((sector) => ({ value: String(sector.id), label: sector.name, disabled: !sector.enabled }))}
          value={String(frame.viewAct)}
          onChange={(id) => send({ action: "sector", sector: Number(id) })}
        />
      </div>
      {(developerBattles.length > 0 || developerEvents.length > 0) && (
        <div className={s.devButtons}>
          {developerBattles.length > 0 && (
            <HudButton tone="action" block={false} disabled={frame.running} onClick={() => openDeveloperBattles(developerBattles, frame.running, send)}>
              自由选关
            </HudButton>
          )}
          {developerEvents.length > 0 && (
            <HudButton tone="action" block={false} disabled={frame.running} onClick={() => openDeveloperEvents(developerEvents, frame.running, send)}>
              触发事件
            </HudButton>
          )}
        </div>
      )}

      {/* xaml:107-114 —— 浮动缩放台 */}
      <div className={s.zoomBar}>
        <ChartZoomBar
          onZoomOut={() => zoomAt(size.w / 2, size.h / 2, -120)}
          onFocus={focusCurrent}
          onZoomIn={() => zoomAt(size.w / 2, size.h / 2, 120)}
        />
      </div>
      {/* RouteChart.cs:167 —— Chart.IsEnabled = !running：进行中整张图不可点，这里再盖一层说明 */}
      <LaunchOverlay running={frame.running === true} />
    </div>
    </HudProvider>
  );
}

/**
 * RouteChart.cs:193-205 —— 一层连线（纯图形）。剧情屏的星图内容格直接复用它，不另画一套。
 * hint = 指针悬停节点的 id（RouteChart.cs:209 inspectedLines）。
 */
export function ChartLinks({ model, hint, className, showConnections }: {
  model: Model;
  hint?: number | null;
  className?: string;
  showConnections?: boolean;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const hinted = hint == null ? [] : model.links.filter((link) => link.from === hint || link.to === hint);
  const hintedKeys = new Set(hinted.map((link) => link.from + "-" + link.to));
  const centre = new Map(model.nodes.map((item) => [item.node.id, item]));
  /** 每条连线一条沿航线方向的渐变（起点亮、终点淡），线的颜色由它给 */
  const paint = (link: Model["links"][number]) => `url(#${uid}-${link.from}-${link.to})`;
  return (
    <svg className={className ? "ss-chart-links " + className : "ss-chart-links"} data-show-connections={showConnections || undefined} width={model.width} height={model.height} aria-hidden>
      <defs>
        {model.links.map((link) => {
          const from = centre.get(link.from);
          const to = centre.get(link.to);
          if (!from || !to) return null;
          return (
            <linearGradient key={link.from + "-" + link.to} id={`${uid}-${link.from}-${link.to}`} gradientUnits="userSpaceOnUse" x1={from.x} y1={from.y} x2={to.x} y2={to.y}>
              <stop offset="0" className="ss-chart-links__from" />
              <stop offset="1" className="ss-chart-links__to" />
            </linearGradient>
          );
        })}
      </defs>
      {model.links
        .filter((link) => !link.travelled && !hintedKeys.has(link.from + "-" + link.to))
        .map((link) => (
          <path key={"distant" + link.from + "-" + link.to} className="ss-chart-links__distant" d={link.d} />
        ))}
      {model.links
        .filter((link) => link.travelled && !hintedKeys.has(link.from + "-" + link.to))
        .map((link) => (
          <g key={"travelled" + link.from + "-" + link.to}>
            <path className="ss-chart-links__under" d={link.d} />
            <path className="ss-chart-links__travelled" d={link.d} style={{ stroke: paint(link) }} />
            <path className="ss-chart-links__flow" d={link.d} />
          </g>
        ))}
      {hinted.map((link) => (
        <g key={"hint" + link.from + "-" + link.to}>
          <path className="ss-chart-links__under" d={link.d} />
          <path className="ss-chart-links__hint" d={link.d} style={{ stroke: paint(link) }} />
        </g>
      ))}
    </svg>
  );
}

/* ───────────── Encounter.cs:9-51 的两个开发者浮窗（按钮在扇区条右侧） ───────────── */

type DictRow = { [key: string]: unknown };

/** Briefing.cs:10-15 —— Field()：对象取 zhCN，其次 enUS */
function field(row: DictRow, key: string): string {
  const value = row[key];
  if (value && typeof value === "object") {
    const localized = value as { zhCN?: string; enUS?: string };
    return localized.zhCN ?? localized.enUS ?? "";
  }
  return value == null ? "" : String(value);
}

/** Encounter.cs:9-33 —— 自由选关：标题 · 种族，按名字/种族筛，开始试玩 → developer_play */
function openDeveloperBattles(catalog: unknown[], running: boolean, send: (action: Action) => void) {
  overlay.push({
    title: "自由选关",
    width: 500,
    height: 440,
    picker: true,
    render: (handle) => <DeveloperBattlePicker catalog={catalog as DictRow[]} running={running} send={send} close={handle.close} />,
  });
}

/** Encounter.cs:34-51 —— 触发开发者事件：一列事件，进入事件 → start_developer_event */
function openDeveloperEvents(catalog: unknown[], running: boolean, send: (action: Action) => void) {
  overlay.push({
    title: "触发开发者事件",
    width: 470,
    height: 300,
    picker: true,
    render: (handle) => <DeveloperEventPicker catalog={catalog as DictRow[]} running={running} send={send} close={handle.close} />,
  });
}

/** 触发开发者事件浮窗：提示 · 一列可选行 · 右下取消；与自由选关同一套 HUD 行与按钮。 */
function DeveloperEventPicker({
  catalog,
  running,
  send,
  close,
}: {
  catalog: DictRow[];
  running: boolean;
  send: (action: Action) => void;
  close: () => void;
}) {
  const s = usePickerStyles();
  return (
    <div className={s.root}>
      <span className={s.hint}>事件奖励与效果会写入当前旅程，不消耗航线节点。</span>
      <div className={s.rows}>
        {catalog.map((entry) => (
          <HudButton
            key={field(entry, "id")}
            tone="row"
            block={false}
            disabled={running}
            onClick={() => {
              close();
              send({ action: "start_developer_event", option: field(entry, "id") });
            }}
          >
            {field(entry, "title")}
          </HudButton>
        ))}
      </div>
      <div className={s.foot}>
        {/* Encounter.cs:49 —— 取消是次按钮 */}
        <HudButton tone="action" block={false} onClick={close}>取消</HudButton>
      </div>
    </div>
  );
}

/** 自由选关浮窗的版式：搜索框 · 一列可选行 · 右下两枚主次按钮（行与按钮都取 HUD 控件）。 */
const usePickerStyles = makeStyles({
  root: { display: "flex", flexDirection: "column", gap: "8px", padding: "16px", height: "100%", boxSizing: "border-box", minHeight: 0 },
  hint: { fontSize: "var(--ss-type-detail)", color: "var(--ss-caption-fg)" },
  /** hud.css 让 .mh-input-shell 在弹性容器里 flex:1（撑满横向剩余宽度）；竖排里会把它拉高，所以套一层不伸缩的块 */
  search: { flexShrink: 0 },
  rows: { flex: 1, minHeight: 0, overflow: "auto", "& > *": { flexShrink: 0 }, display: "flex", flexDirection: "column", gap: "3px" },
  foot: { display: "flex", justifyContent: "flex-end", gap: "6px", flexShrink: 0 },
});

function DeveloperBattlePicker({
  catalog,
  running,
  send,
  close,
}: {
  catalog: DictRow[];
  running: boolean;
  send: (action: Action) => void;
  close: () => void;
}) {
  const { gameDisplayMode } = useDisplay();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  /** Encounter.cs:15-20 —— Filter() 每筛一次就把 SelectedIndex 复位到 0，高亮行与发出去的那一行必须同一行 */
  useEffect(() => {
    setSelected(0);
  }, [query]);
  const rows = catalog
    .map((row) => ({ id: Number(row.id), text: field(row, "title") + "　·　" + field(row, "race") }))
    .filter((row) => row.text.toLowerCase().includes(query.trim().toLowerCase()));
  const s = usePickerStyles();
  return (
    <div className={s.root}>
      <span className={s.hint}>星图上的战斗照常结算。在此试玩会沿用当前配置，结果仅保存在试玩期间。</span>
      <div className={s.search}>
        <HudInput value={query} onChange={setQuery} placeholder="按关卡名称或种族筛选" ariaLabel="按关卡名称或种族筛选" />
      </div>
      <div className={s.rows}>
        {rows.map((row, index) => (
          <HudButton key={row.id + ":" + index} tone="row" selected={index === selected} aria-pressed={index === selected} onClick={() => setSelected(index)}>
            {row.text}
          </HudButton>
        ))}
        {rows.length === 0 && <span className={s.hint}>没有匹配的关卡。</span>}
      </div>
      <div className={s.foot}>
        {/* OptionsDialog.cs:14-17 —— 次按钮取消，主按钮开始试玩（禁用态照旧：进行中 / 没有匹配行） */}
        <HudButton tone="action" block={false} onClick={close}>取消</HudButton>
        <HudButton
          tone="hero"
          block={false}
          disabled={running || rows.length === 0}
          onClick={() => {
            const row = rows[selected] ?? rows[0];
            if (!row) return;
            close();
            send({ action: "developer_play", mission: row.id, displayMode: gameDisplayMode });
          }}
        >
          开始试玩
        </HudButton>
      </div>
    </div>
  );
}
