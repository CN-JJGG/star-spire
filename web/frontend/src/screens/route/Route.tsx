import { useEffect, useMemo, useRef, useState } from "react";
import { useSession } from "../../session/store";
import { send } from "../../session/connect";
import type { RouteFrame } from "../../protocol/events";
import { Button } from "../../ui/Button";
import { t, useLang } from "../../i18n";
import { RouteHud } from "./RouteHud";
import { RouteNodeView } from "./RouteNode";
import { layoutChart } from "./routeLayout";
import "./route.css";

/**
 * 星图 —— 移植 slay_command_ui.build_chart() / refresh_route() / draw_edges()。
 *
 * 航线连线按 route.chart[].next 画在节点下面（与 Kivy 的 canvas.before 同层，名称牌会挡住线）：
 * 层间竖向、层内斜向，走过的边绿、当前可走的边亮、其余压暗。
 * 无尽模式按 resolve_endless_positions 的三列排布，负数 id 的历史节点按 24 个一页分页
 * （endless_chart_nodes），图例条末尾出现「较早航线 / 较新航线」。
 * 层标：每层左侧「第 N 层」（build_chart 的 floor_labels），画在节点之后，与 Kivy 同层序。
 * 缩放：滚轮（×1.12，对齐 Kivy 的 on_scroll）与图例条里的滑杆（slay_command_ui.py:1029-1038）
 * 同改一个值，范围 0.05–1.5，百分比是 62 宽那一格。
 * 平移：滚动条已全局隐藏（ui/pan.ts），按住左键拖动即可移动画布。
 */

const MIN_ZOOM = 0.05;
const MAX_ZOOM = 1.5;
/** endless_chart_nodes：每页 24 个历史节点。 */
const HISTORY_PAGE = 24;
const clampZoom = (value: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value));
/** 层数文案按 Kivy 的前后缀拼法（slay_command_ui.py:1017）：中文「第 N 层」/ 英文「Floor N」。 */
function floorText(floor: number): string {
  return `${t("route.floor.prefix")}${floor}${t("route.floor.suffix")}`;
}

/**
 * 图例正文 = build_chart 的 legend_text（slay_command_ui.py:1010-1022）：
 *   星区航线   [b]星区航线[/b]    ◉ 可选    ◉ 已完成    ◉ 高危   ← 三个色标只在这一支出现
 *   无尽航线   [b]无尽航线[/b] · 第 N 层
 *   冒险航线   [b]冒险航线[/b] · {当前幕名} · 第 N 层               ← 取 frontier 节点的 act，不是正在浏览的幕
 * 幕名按帧里的 activeAct 去 sectors（= act_titles）里查；floor 已是 act_floor+1（session.py 的 route emit）。
 * 旧写法拿 mode === "adventure" 认冒险 —— 那是标准模式的 game_mode，这一支整支判反了。
 */
function LegendText({ route }: { route: RouteFrame }) {
  if (route.mode === "endless") {
    return <><b>{t("route.legend.endless")}</b> · {floorText(route.floor)}</>;
  }
  if (route.adventureMode === true) {
    const act = (route.sectors ?? []).find((sector) => sector.id === route.activeAct)?.name ?? route.sector;
    return <><b>{t("route.legend.adventure")}</b> · {act} · {floorText(route.floor)}</>;
  }
  return (
    <>
      <b>{t("route.legend.sector")}</b>
      <span className="route__mark route__mark--open">{t("route.legend.open")}</span>
      <span className="route__mark route__mark--done">{t("route.legend.done")}</span>
      <span className="route__mark route__mark--risk">{t("route.legend.risk")}</span>
    </>
  );
}

export function Route() {
  useLang(); // 订阅语言：setLang 之后本屏重渲染。
  const { route } = useSession();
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

      {/* build_chart 的图例条：52 高、padding [14,4]、字号 15；右起 事件效果 94 / 缩放区 390 / 翻页 194。 */}
      <div className="route__legend sc2-panel">
        <p className="route__legendText">
          <LegendText route={route} />
          {/* 数据过期那句是 legend_text 的第二行（:1013 的 \n + FFAA66）。 */}
          {route.outdated && (
            <>
              <br />
              <span className="route__legendWarn">{t("route.legend.outdated")}</span>
            </>
          )}
        </p>
        <Button className="route__effects" onClick={() => send({ action: "effects" })}>{t("route.effects")}</Button>
        {/* 缩放区 390 = 滑杆 208 + 百分比 62 + 适应窗口 104（:1023-1035）。 */}
        <div className="route__zoom">
          <input
            className="route__slider"
            type="range"
            min={MIN_ZOOM}
            max={MAX_ZOOM}
            step={0.01}
            value={zoom}
            aria-label={t("route.fit")}
            onChange={(event) => setZoom(clampZoom(Number(event.target.value)))}
          />
          <output className="route__percent" aria-live="polite">{Math.round(zoom * 100)}%</output>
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
