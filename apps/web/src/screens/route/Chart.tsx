import { Input, makeStyles } from "@fluentui/react-components";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AssetImage, BlueAction, DefaultAction, MiniAction, SectorTab, Tile, overlay } from "../../ui";
import { useSession } from "../../session/client";
import type { Action } from "../../protocol/actions";
import type { RouteFrame } from "../../protocol/frames";
import { CenterOffset, LayerPitch, NodeDiameter, NodeWidth, buildChart, dockRace, routeIcon, type Model } from "./layout";
import { RouteNode } from "./Node";

/**
 * RouteChart.cs —— 星图视口：节点定位、连线、缩放、拖拽平移、扇区切换。
 * 定位与连线几何在 layout.ts（纯函数，可单测）；节点在 Node.tsx（RouteNode.cs）。
 *
 * 连线是纯图形（SVG <path>，PORT-CONTRACT 允许），交互一律走 src/ui 的控件：
 * 节点 = NodeButton、扇区 = SectorTab、缩放台 = MiniAction、开发者按钮 = DefaultAction。
 */
export { CenterOffset, NodeDiameter, NodeWidth } from "./layout";
export { chartSize } from "./layout";
export { routeIcon } from "./layout";

/** RouteChart.cs:49 —— ScaleTransform 钳位 .05 … 1.5 */
const MIN_SCALE = 0.05;
const MAX_SCALE = 1.5;
/** RouteNode.cs:12 —— ChartWire = ChartInk(70,108,131) */
const WIRE = "#466c83";
/** RouteChart.cs:203 —— 已走通的连线 Brushes.SkyBlue */
const TRAVELLED = "skyblue";
/** RouteChart.cs:205 —— 悬停节点的相邻连线 Brushes.LightCyan */
const INSPECTED = "lightcyan";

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
  /** xaml:92-95 —— 三层背景图 + 渐变罩；都不吃指针 */
  layer: { position: "absolute", inset: "0", pointerEvents: "none", border: "none", background: "transparent" },
  scroller: { position: "absolute", inset: "0", overflow: "auto", scrollbarWidth: "none" },
  /**
   * 视口内容层：在流内撑出 width×height 交给 scroller 滚（xaml:96 的 Canvas）。
   * 不能 position:absolute —— 脱离流后父级算不出高度，滚动原点与横向居中一起失效。
   */
  content: { position: "relative" },
  /** xaml:96 —— Canvas 的 ScaleTransform（LayoutTransform），原点左上 */
  canvas: { position: "absolute", left: "0", top: "0", transformOrigin: "0 0" },
  svg: { position: "absolute", left: "0", top: "0", pointerEvents: "none", overflow: "visible" },
  /** RouteChart.cs:118/196 —— Canvas.SetLeft/SetTop；外边宽高由 RouteNode.cs:41 的 NodeWidth-2+2 撑开（Node.tsx） */
  placed: { position: "absolute" },
  /** xaml:99-104 —— 扇区条：Top · Margin 16,12,16,0 */
  sectorBar: { position: "absolute", left: "16px", right: "16px", top: "12px", display: "flex", justifyContent: "space-between", alignItems: "flex-start", pointerEvents: "none" },
  /** 扇区条：页签顶对齐成一排（页签自己 30px 高，不被开发按钮那一栏拉高） */
  sectorFrame: { display: "flex", alignItems: "flex-start", pointerEvents: "auto" },
  sectorFrame: { pointerEvents: "auto", display: "flex", padding: "4px", borderRadius: "4px", background: "rgba(7,22,36,0.784)", border: "1px solid #396380" },
  devButtons: { pointerEvents: "auto", display: "flex", gap: "4px" },
  /** xaml:108-114 —— 缩放台：Bottom/Right · Margin 0,0,16,14 */
  zoomBar: {
    position: "absolute",
    right: "16px",
    bottom: "14px",
    padding: "4px",
    borderRadius: "4px",
    background: "rgba(7,21,34,0.784)",
    border: "1px solid #345a75",
    display: "flex",
    alignItems: "center",
  },
  /** xaml:110/112 —— 加减号 MinWidth 30 · Padding 8,3 */
  zoomStep: { minWidth: "30px", padding: "3px 8px", margin: "0 3px 0 0" },
  zoomFocus: { padding: "3px 10px", margin: "0 3px 0 0" },
});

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
    pendingZoom.current = { lx: (el.scrollLeft + cx) / current, ly: (el.scrollTop + cy) / current, cx, cy };
    scaleRef.current = target;
    setScale(target);
  }, []);

  useEffect(() => {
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
    const onWheel = (event: WheelEvent) => {
      const rect = el.getBoundingClientRect();
      /** RouteChart.cs:35-38 —— WPF 的 e.Delta 上滚为正，浏览器 deltaY 上滚为负；取反才是同一个手势 */
      zoomAt(event.clientX - rect.left, event.clientY - rect.top, -event.deltaY);
      event.preventDefault();
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  /** RouteChart.cs:152-166 InspectChartPointer —— 按层带与 x 区间找悬停节点 */
  const inspectAt = useCallback(
    (clientX: number, clientY: number) => {
      const el = scroller.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const x = (el.scrollLeft + clientX - rect.left) / scaleRef.current;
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
    [model.layers],
  );

  /** RouteChart.cs:43-48 ChartFocusClick —— 1 倍 + 横向居中 + 当前行落在 62% */
  const focusCurrent = () => {
    const el = scroller.current;
    if (!el) return;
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

  return (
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
            setInspected(null);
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
            <ChartLinks model={model} hint={inspected} className={s.svg} />
            {model.nodes.map((item) => (
              <div key={item.node.id} className={s.placed} style={{ left: item.x - CenterOffset, top: item.y - NodeDiameter / 2 - 1 }}>
                <RouteNode
                  node={item.node}
                  icon={routeIcon(item.node.kind, item.node.world)}
                  race={dockRace(frame.race)}
                  enabled={!locked && !frame.running && (item.node.state === "open" || item.node.preview || item.node.free)}
                  onInspect={setInspected}
                  onActivate={(id) => {
                    if (locked) return;
                    setLocked(true);
                    onSelect(id, item.node.preview);
                  }}
                />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* xaml:98-105 —— 浮动扇区条 */}
      <div className={s.sectorBar}>
        <div className={s.sectorFrame}>
          {frame.sectors.map((sector) => (
            <SectorTab
              key={sector.id}
              selected={sector.id === frame.viewAct}
              disabled={!sector.enabled}
              onClick={() => send({ action: "sector", sector: sector.id })}
            >
              {sector.name}
            </SectorTab>
          ))}
        </div>
        {(developerBattles.length > 0 || developerEvents.length > 0) && (
          <div className={s.devButtons}>
            {developerBattles.length > 0 && (
              <DefaultAction disabled={frame.running} style={{ padding: "4px 14px", margin: 0 }} onClick={() => openDeveloperBattles(developerBattles, frame.running, send)}>
                自由选关
              </DefaultAction>
            )}
            {developerEvents.length > 0 && (
              <DefaultAction disabled={frame.running} style={{ padding: "4px 14px", margin: 0 }} onClick={() => openDeveloperEvents(developerEvents, frame.running, send)}>
                触发事件
              </DefaultAction>
            )}
          </div>
        )}
      </div>

      {/* xaml:107-114 —— 浮动缩放台 */}
      <div className={s.zoomBar}>
        <MiniAction className={s.zoomStep} title="缩小星图" onClick={() => zoomAt(size.w / 2, size.h / 2, -120)}>
          －
        </MiniAction>
        <MiniAction className={s.zoomFocus} title="聚焦当前可前进星区" onClick={focusCurrent}>
          定位当前
        </MiniAction>
        <MiniAction className={s.zoomStep} style={{ margin: 0 }} title="放大星图" onClick={() => zoomAt(size.w / 2, size.h / 2, 120)}>
          ＋
        </MiniAction>
      </div>
    </div>
  );
}

/**
 * RouteChart.cs:193-205 —— 一层连线（纯图形）。剧情屏的星图内容格直接复用它，不要再画一套。
 * hint = 指针悬停节点的 id（RouteChart.cs:209 inspectedLines）。
 */
export function ChartLinks({ model, hint, className }: { model: Model; hint?: number | null; className?: string }) {
  const hinted = hint == null ? [] : model.links.filter((link) => link.from === hint || link.to === hint);
  return (
    <svg className={className} width={model.width} height={model.height} aria-hidden>
      {(["distant", "travelled"] as const).map((kind) => {
        const subset = model.links.filter((link) => (kind === "travelled") === link.travelled);
        if (subset.length === 0) return null;
        const weight = kind === "travelled" ? 2.1 : 1.35;
        const ink = kind === "travelled" ? TRAVELLED : WIRE;
        return (
          <g key={kind}>
            {subset.map((link) => (
              <path key={kind + link.from + "-" + link.to} d={link.d} fill="none" stroke="black" strokeOpacity={0.45} strokeWidth={weight + 2} />
            ))}
            {subset.map((link) => (
              <path key={kind + "ink" + link.from + "-" + link.to} d={link.d} fill="none" stroke={ink} strokeWidth={weight} />
            ))}
          </g>
        );
      })}
      {hinted.map((link) => (
        <path key={"hint" + link.from + "-" + link.to} d={link.d} fill="none" stroke={INSPECTED} strokeOpacity={0.92} strokeWidth={2.25} />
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
    render: (handle) => <DeveloperBattlePicker catalog={catalog as DictRow[]} running={running} send={send} close={handle.close} />,
  });
}

/** Encounter.cs:34-51 —— 触发开发者事件：一列事件，进入事件 → start_developer_event */
function openDeveloperEvents(catalog: unknown[], running: boolean, send: (action: Action) => void) {
  overlay.push({
    title: "触发开发者事件",
    width: 470,
    height: 300,
    render: (handle) => (
      <div style={{ display: "flex", flexDirection: "column", gap: "8px", padding: "18px", height: "100%", boxSizing: "border-box" }}>
        <span>事件奖励与效果会写入当前旅程，不消耗航线节点。</span>
        <div style={{ flex: 1, overflow: "auto", display: "flex", flexDirection: "column", gap: "3px" }}>
          {(catalog as DictRow[]).map((entry) => (
            <BlueAction
              key={field(entry, "id")}
              disabled={running}
              onClick={() => {
                handle.close();
                send({ action: "start_developer_event", option: field(entry, "id") });
              }}
            >
              {field(entry, "title")}
            </BlueAction>
          ))}
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          {/* Encounter.cs:49 —— ActionButton：默认 Button 皮肤 */}
          <DefaultAction style={{ height: "34px", padding: "3px 12px", margin: "3px" }} onClick={handle.close}>取消</DefaultAction>
        </div>
      </div>
    ),
  });
}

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
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  /** Encounter.cs:15-20 —— Filter() 每筛一次就把 SelectedIndex 复位到 0，高亮行与发出去的那一行必须同一行 */
  useEffect(() => {
    setSelected(0);
  }, [query]);
  const rows = catalog
    .map((row) => ({ id: Number(row.id), text: field(row, "title") + "　·　" + field(row, "race") }))
    .filter((row) => row.text.toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "6px", padding: "16px", height: "100%", boxSizing: "border-box" }}>
      <span style={{ color: "lightsteelblue" }}>星图上的战斗照常结算。在此试玩会沿用当前配置，结果仅保存在试玩期间。</span>
      <Input value={query} onChange={(_, data) => setQuery(data.value)} placeholder="按关卡名称或种族筛选" />
      <div style={{ flex: 1, overflow: "auto", display: "flex", flexDirection: "column", gap: "2px" }}>
        {rows.map((row, index) => (
          <Tile key={row.id + ":" + index} selected={index === selected} onClick={() => setSelected(index)}>
            <span style={{ padding: "3px 8px" }}>{row.text}</span>
          </Tile>
        ))}
        {rows.length === 0 && <span style={{ color: "lightsteelblue" }}>没有匹配的关卡。</span>}
      </div>
      <div style={{ display: "flex", justifyContent: "flex-end", gap: "6px" }}>
        {/* OptionsDialog.cs:14-17 —— ActionButton：默认 Button 皮肤、Height 34、Padding 12,3、Margin 3 */}
        <DefaultAction style={{ height: "34px", padding: "3px 12px", margin: "3px" }} onClick={close}>取消</DefaultAction>
        <DefaultAction
          style={{ height: "34px", padding: "3px 12px", margin: "3px" }}
          disabled={running || rows.length === 0}
          onClick={() => {
            const row = rows[selected] ?? rows[0];
            if (!row) return;
            close();
            /** Encounter.cs:25 —— windowed 取 DisplayOptions.GameWindowed；Web 端暂无画面选项，按 false 发 */
            send({ action: "developer_play", mission: row.id, windowed: false });
          }}
        >
          开始试玩
        </DefaultAction>
      </div>
    </div>
  );
}
