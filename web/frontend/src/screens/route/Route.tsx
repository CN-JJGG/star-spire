import { useEffect, useMemo, useRef, useState } from "react";
import { useSession } from "../../session/store";
import { send } from "../../session/connect";
import type { RouteFrame } from "../../protocol/events";
import { Button } from "../../ui/Button";
import { Toggle } from "../../ui/blocks";
import { t, useLang, type Key } from "../../i18n";
import { RouteHud } from "./RouteHud";
import { RouteNodeView } from "./RouteNode";
import { layoutChart } from "./routeLayout";
import { usePanelsOpen } from "./panels";
import "./route.css";

/**
 * 星图 —— 移植 slay_command_ui.build_chart() / refresh_route() / draw_edges()。
 *
 * 航线连线按 route.chart[].next 画在节点下面（与 Kivy 的 canvas.before 同层，名称牌会挡住线）：
 * 层间竖向、层内斜向，走过的边绿、当前可走的边亮、其余压暗。
 * 无尽模式按 resolve_endless_positions 的三列排布，负数 id 的历史节点按 24 个一页分页
 * （endless_chart_nodes），图例条末尾出现「较早航线 / 较新航线」。
 * 层标：每层左侧「第 N 层」（build_chart 的 floor_labels），画在节点之后，与 Kivy 同层序。
 * 缩放：滚轮（×1.12，对齐 Kivy 的 on_scroll），以指针为锚点，范围 0.05–1.5；不再有滑杆。
 * 平移：滚动条已全局隐藏（ui/pan.ts），按住左键拖动即可移动画布。
 */

const MIN_ZOOM = 0.05;
const MAX_ZOOM = 1.5;
/** endless_chart_nodes：每页 24 个历史节点。 */
const HISTORY_PAGE = 24;
const clampZoom = (value: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value));
/**
 * 工具条的面板入口（发送的 action 走 App.tsx 的帧推导：shop > inventory > facility）。
 * 文案只有「商店」有 Kivy 原文（slay_command_ui.py:335 的 lang('Shop','商店')）；仓库在 Kivy 叫
 * 「军需品档案」（同处）与热键「背包」（slay_display.py:196），设施整页是 slay_commander_ui.py 的
 * 指挥官页、Kivy 没有这个词 —— 这两个按功能名。尺寸同本条的 control()：高 30、字号 13
 * （slay_command_ui.py:1021-1044 的图例条）。
 */
const PANEL_ENTRIES: [Key, "shop" | "inventory" | "facility"][] = [
  ["route.entryShop", "shop"],
  ["route.entryInventory", "inventory"],
  ["route.entryFacility", "facility"],
];

/**
 * 商店/仓库关着时的屏内提示。Kivy 的做法是把顶栏按钮藏起来（slay_command_ui.py:1554-1557
 * 的 width=0），没有文案；浏览器里藏起来只剩「按钮没了」，所以给一句话。
 * i18n 词条表不在本次可改范围（App/设置屏在并行改），先按 App.tsx 的 L(zh, en) 写法就地给双语。
 * TODO(i18n): 合并后挪进 i18n 表。
 */
const panelsClosed = (lang: string) =>
  lang === "enUS"
    ? "No merchant is open here: shop and inventory stay closed."
    : "本层没有开启的商贩：商店与仓库暂不可开。";

/** 顶栏「原始进化腔」入口（slay_command_ui.py:1447-1448 的按钮与 tooltip）；词条表不归本屏改。 */
const primalEntry = (lang: string) => (lang === "enUS" ? "Primal Evolution Chamber" : "原始进化腔");
const primalHint = (lang: string) =>
  lang === "enUS" ? "Primal Evolution Chamber · primal organs and gene editing" : "原始进化腔 · 原始器官与基因改造";

/** 受 merchant_open 限制的两个入口（slay_theme.py:585 只查商店；仓库按同一门槛一并拦，见 panels.ts）。 */
const GATED = new Set(["shop", "inventory"]);

/** 层数文案按 Kivy 的前后缀拼法（slay_command_ui.py:1017）：中文「第 N 层」/ 英文「Floor N」。 */
function floorText(floor: number): string {
  return `${t("route.floor.prefix")}${floor}${t("route.floor.suffix")}`;
}

function legendTitle(route: RouteFrame): string {
  if (route.mode === "endless") return `${t("route.legend.endless")} · ${floorText(route.floor)}`;
  if (route.mode === "adventure") return `${t("route.legend.adventure")} · ${route.sector} · ${floorText(route.floor)}`;
  return t("route.legend.sector");
}

export function Route() {
  const lang = useLang(); // 订阅语言：setLang 之后本屏重渲染。
  const { route } = useSession();
  const panels = usePanelsOpen();
  const [zoom, setZoom] = useState(1);
  const [historyPage, setHistoryPage] = useState(0);
  const viewport = useRef<HTMLDivElement>(null);
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;

  // 滚轮缩放：以指针位置为锚点（React 的 onWheel 是被动的，preventDefault 不生效，所以挂原生监听）。
  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const current = zoomRef.current;
      const next = clampZoom(current * (event.deltaY < 0 ? 1.12 : 1 / 1.12));
      if (next === current) return;
      const rect = el.getBoundingClientRect();
      const cx = event.clientX - rect.left;
      const cy = event.clientY - rect.top;
      const anchorX = (el.scrollLeft + cx) / current;
      const anchorY = (el.scrollTop + cy) / current;
      setZoom(next);
      requestAnimationFrame(() => {
        el.scrollLeft = anchorX * next - cx;
        el.scrollTop = anchorY * next - cy;
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [route]);

  const endless = route?.mode === "endless";
  // endless_chart_nodes：负数 id 是历史航迹，按 24 个一页；非负数（当前可选）永远显示。
  const history = useMemo(
    () => (route?.chart ?? []).filter((node) => node.id < 0).map((node) => node.id).sort((a, b) => a - b),
    [route],
  );
  const pages = Math.max(1, Math.ceil(history.length / HISTORY_PAGE));
  const page = Math.min(Math.max(0, historyPage), pages - 1);
  const chart = useMemo(() => {
    const nodes = route?.chart ?? [];
    if (!endless) return nodes;
    const visible = new Set(history.slice(page * HISTORY_PAGE, (page + 1) * HISTORY_PAGE));
    return nodes.filter((node) => node.id >= 0 || visible.has(node.id));
  }, [route, endless, history, page]);
  // 「航线状态」里「当前可前往」的名单：route 帧 frontier=true 就是可启动的那批
  // （session.py:295 传给 chart_snapshot 的 reachable = missions = current_frontier ∩ can_launch）。
  const available = useMemo(
    () => [...new Set((route?.chart ?? []).filter((node) => node.frontier).map((node) => node.name).filter(Boolean))],
    [route],
  );
  const layout = useMemo(() => (route ? layoutChart(chart, endless) : null), [route, chart, endless]);

  // build_chart：scroll_x=.5（横居中）且 scroll_y=0（从入口层看起，航线自下而上）。
  const focusKey = route
    ? `${route.viewAct}/${route.chart?.length ?? 0}/${layout?.height ?? 0}/${page}`
    : "";

  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
    el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2;
  }, [focusKey]);

  if (!route || !layout) return <div className="route route--empty">{t("route.waiting")}</div>;

  const fit = () => {
    const el = viewport.current;
    if (!el) return;
    setZoom(clampZoom(Math.min(el.clientWidth / layout.width, el.clientHeight / layout.height)));
    requestAnimationFrame(() => {
      el.scrollTop = el.scrollHeight;
      el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2;
    });
  };

  return (
    <div className="route">
      <RouteHud route={route} />

      <div className="route__sectors" role="tablist" aria-label={t("route.sectors")}>
        {(route.sectors ?? []).map((sector) => (
          <button
            key={sector.id}
            type="button"
            role="tab"
            aria-selected={sector.id === route.viewAct}
            className={`route__sector${sector.id === route.viewAct ? " route__sector--on" : ""}`}
            disabled={!sector.enabled}
            onClick={() => send({ action: "sector", sector: sector.id })}
          >
            {sector.name}
          </button>
        ))}
      </div>

      <div className="route__legend">
        <span className="route__legend-title">{legendTitle(route)}</span>
        <span className="route__legend-item route__legend-item--open">{t("route.legend.open")}</span>
        <span className="route__legend-item route__legend-item--done">{t("route.legend.done")}</span>
        <span className="route__legend-item route__legend-item--risk">{t("route.legend.risk")}</span>
        {route.outdated && (
          <span className="route__legend-warn">{t("route.legend.outdated")}</span>
        )}
        {!panels && (
          <span className="route__legend-warn" role="status">{panelsClosed(lang)}</span>
        )}
        <Button className="route__effects" onClick={() => send({ action: "effects" })}>{t("route.effects")}</Button>
        {/* 面板入口自成一组：组名取三个入口名（不新增 i18n 键），inline flex 保持图例条原间距。 */}
        <div
          role="group"
          aria-label={PANEL_ENTRIES.map(([label]) => t(label)).join(" / ")}
          style={{ display: "flex", gap: 14, alignItems: "center" }}
        >
          {PANEL_ENTRIES.map(([label, action]) => (
            <Button
              key={action}
              className="route__entry"
              disabled={GATED.has(action) && !panels}
              title={route.running ? t("route.entryRunning") : !panels && GATED.has(action) ? panelsClosed(lang) : undefined}
              onClick={() => send({ action })}
            >
              {t(label)}
            </Button>
          ))}
        </div>
        {/* 德哈卡顶栏入口：slay_command_ui.py:1435-1456 的 refresh_dehaka_header —— 只有德哈卡旅程有，
            state_ready 且未在关卡中才可点。Kivy 点它直接开进化腔；React 的进化腔挂在设施页，
            所以发 facility 帧，面板挂上后 PrimalPanels 自己发 primal_open。 */}
        {route.commander === "dehaka" ? (
          <Button
            className="route__entry route__entry--primal"
            disabled={route.stateReady !== true || route.running}
            title={route.running ? t("route.entryRunning") : primalHint(lang)}
            onClick={() => send({ action: "facility" })}
          >
            {primalEntry(lang)}
          </Button>
        ) : null}
        <Button
          className="route__save"
          disabled={route.running}
          title={route.running ? t("route.saveBlocked") : undefined}
          onClick={() => send({ action: "save_prompt" })}
        >
          {t("route.save")}
        </Button>
        {/* 自由选关只在冒险模式、且后端接受该动作时（未在关卡中）出现；见 actions/route.py:8。 */}
        {route.mode === "adventure" && !route.running && (
          <Toggle
            className="route__free"
            checked={route.freeSelect}
            label={t("route.freeSelect")}
            hint={t("route.freeSelectHint")}
            onChange={(enabled) => send({ action: "set_free_select", enabled })}
          />
        )}
        <div className="route__zoom">
          <span className="route__zoom-hint">{t("route.zoomHint")}</span>
          <output aria-live="polite">{Math.round(zoom * 100)}%</output>
          <Button className="route__fit" onClick={fit}>{t("route.fit")}</Button>
        </div>
        {endless && pages > 1 && (
          <div className="route__history">
            <Button disabled={page >= pages - 1} onClick={() => setHistoryPage(page + 1)}>{t("route.historyOlder")}</Button>
            <span className="route__history-page">{page + 1}/{pages}</span>
            <Button disabled={page <= 0} onClick={() => setHistoryPage(page - 1)}>{t("route.historyNewer")}</Button>
          </div>
        )}
      </div>

      <div className="route__viewport" ref={viewport}>
        {layout.nodes.length === 0 ? (
          <p className="route__empty">{t("route.empty")}</p>
        ) : (
          <div className="route__canvas" style={{ width: layout.width * zoom, height: layout.height * zoom }}>
            <div
              className="route__stage"
              style={{ width: layout.width, height: layout.height, transform: `scale(${zoom})` }}
            >
              <svg className="route__wires" width={layout.width} height={layout.height} aria-hidden>
                {layout.edges.map((edge) => (
                  <g
                    key={edge.id}
                    className={`route-wire route-wire--r${edge.rank}${edge.abandoned ? " route-wire--abandoned" : ""}`}
                  >
                    {edge.rank > 0 && <path className="route-wire__halo" d={edge.path} />}
                    <path className="route-wire__line" d={edge.path} />
                  </g>
                ))}
              </svg>
              {layout.nodes.map((placed) => (
                <RouteNodeView key={placed.node.id} node={placed.node} left={placed.left} top={placed.top} available={available} />
              ))}
              {layout.labels.map((label) => (
                <span key={label.layer} className="route__floor" style={{ left: label.left, top: label.top }}>
                  {floorText(label.layer + 1)}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
