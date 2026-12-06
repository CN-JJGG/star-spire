import type { RouteNode } from "../../protocol/events";

/**
 * 星图布局 —— 照抄 slay_command_ui.build_chart()、resolve_route_positions()、
 * resolve_endless_positions() 与 draw_edges()：
 * 节点 205×165，层距 235（无尽 205），层内最小间距 dp(228)，整图最小 950 宽、底部留 125，
 * margin dp(120)（无尽 dp(160) 三列），节点 x 优先用后端 route_x（0–1 分数），否则按 lane 落点。
 *
 * 这里与 Kivy 不等价：Kivy 用 Scatter 缩放并直接摆 Button 的 pos（左下角），
 * 这里算成左上角交给 CSS transform: scale()；Kivy 的固有 1px 抖动偏移（mid*37+layer*19 取模）未移植。
 * 无尽模式的列数取节点的 lane_count（缺省 3、最少 2），同层按该层最大值对齐列心。
 * 航线连线把 draw_edges 的贝塞尔 + 出入短干算成 SVG path，rank 由节点状态决定。
 * 层标照抄 build_chart :1101-1107 的 95×35「第 N 层」；Kivy 只在无尽模式加，这里两种模式都画。
 * 层标文字由 Route.tsx 用 t() 拼（前缀/后缀两条词条），本文件不碰 i18n —— 它没有订阅语言的入口。
 */

export const NODE_W = 205;
export const NODE_H = 165;
export const LANE_GAP = 228;
export const LAYER_GAP = 235;
export const ENDLESS_LAYER_GAP = 205;
const MARGIN = 120;
/** resolve_endless_positions：margin=dp(160)，lane_count 缺省三列。 */
const ENDLESS_MARGIN = 160;
const ENDLESS_COLUMNS = 3;
/** decorate_node：光环上沿 b.y+dp(151)、名称牌下沿 b.y+dp(2)，换算成俯视坐标。 */
const RING_TOP = 14;
const PLATE_BOTTOM = 163;
const CENTER_X = NODE_W / 2;

export interface PlacedNode {
  node: RouteNode;
  left: number;
  top: number;
}

/** draw_edges 的 rank：2 已走过 / 1 可从当前节点抵达 / 0 其余；abandoned 决定压暗程度。 */
export interface ChartEdge {
  id: string;
  path: string;
  rank: 0 | 1 | 2;
  abandoned: boolean;
}

/** build_chart 的 floor_labels：每层左侧 95×35 的「第 N 层」。 */
export interface ChartLabel {
  layer: number;
  left: number;
  top: number;
}

export interface ChartLayout {
  width: number;
  height: number;
  nodes: PlacedNode[];
  edges: ChartEdge[];
  labels: ChartLabel[];
}

function endlessNodes(
  layers: number[],
  rows: Map<number, RouteNode[]>,
  width: number,
  height: number,
): PlacedNode[] {
  const placed: PlacedNode[] = [];
  layers.forEach((layer, index) => {
    const row = rows.get(layer) ?? [];
    // Kivy 逐节点取 lane_count；同层不一致时按该层最大列数对齐列心。
    const count = Math.max(2, ...row.map((node) => node.lane_count ?? ENDLESS_COLUMNS));
    for (const node of row) {
      const lane = Math.max(0, Math.min(count - 1, node.lane));
      const center = ENDLESS_MARGIN + ((width - 2 * ENDLESS_MARGIN) * lane) / (count - 1);
      placed.push({ node, left: center - NODE_W / 2, top: height - (30 + index * ENDLESS_LAYER_GAP + NODE_H) });
    }
  });
  return placed;
}

function routeNodes(
  chart: RouteNode[],
  layers: number[],
  rows: Map<number, RouteNode[]>,
  width: number,
  height: number,
  layerGap: number,
): PlacedNode[] {
  const lanes = chart.map((node) => node.lane);
  const low = Math.min(...lanes);
  const span = Math.max(1, Math.max(...lanes) - low);
  const placed: PlacedNode[] = [];

  layers.forEach((layer, index) => {
    const row = rows.get(layer) ?? [];
    const targets = row
      .map((node) => {
        const fraction = node.x ?? 0.12 + (0.76 * (node.lane - low)) / span;
        const x = Math.max(MARGIN, Math.min(width - MARGIN, fraction * width));
        return { node, x };
      })
      .sort((a, b) => a.x - b.x || a.node.lane - b.node.lane || a.node.id - b.node.id);

    // Kivy：从左到右保证 228 间距，再从右往左/从左往右收进 [margin, width-margin]。
    const xs = targets.map((target) => target.x);
    for (let i = 1; i < xs.length; i += 1) xs[i] = Math.max(xs[i], xs[i - 1] + LANE_GAP);
    if (xs.length > 0 && xs[xs.length - 1] > width - MARGIN) {
      xs[xs.length - 1] = width - MARGIN;
      for (let i = xs.length - 2; i >= 0; i -= 1) xs[i] = Math.min(xs[i], xs[i + 1] - LANE_GAP);
    }
    if (xs.length > 0 && xs[0] < MARGIN) {
      const delta = MARGIN - xs[0];
      for (let i = 0; i < xs.length; i += 1) xs[i] += delta;
    }

    const bottom = 30 + index * layerGap;
    targets.forEach((target, i) => {
      placed.push({ node: target.node, left: xs[i] - NODE_W / 2, top: height - (bottom + NODE_H) });
    });
  });

  return placed;
}

/** draw_edges 的 rank 判定。Kivy 的 traversed_edge_pairs 协议没有，两端都已完成即视为走过。 */
function edgeRank(src: RouteNode, dst: RouteNode): 0 | 1 | 2 {
  if (src.state === "done" && dst.state === "done") return 2;
  const from = src.state === "done" || src.state === "selected";
  const to = dst.state === "open" || dst.state === "selected";
  return from && to ? 1 : 0;
}

/**
 * draw_edges：起点在上层光环外、终点在目标名称牌下沿，各留 2–12px 竖干，
 * 中间是 rise 抬起的二次控制三次贝塞尔。Kivy 的 y 向上，这里直接写成俯视坐标。
 */
function buildEdges(nodes: PlacedNode[]): ChartEdge[] {
  const byId = new Map(nodes.map((item) => [item.node.id, item]));
  const edges: ChartEdge[] = [];
  for (const src of nodes) {
    for (const dstId of src.node.next) {
      const dst = byId.get(dstId);
      if (!dst) continue;
      const sx = src.left + CENTER_X;
      const dx = dst.left + CENTER_X;
      const sy = src.top + RING_TOP;
      const dy = dst.top + PLATE_BOTTOM;
      const stem = Math.min(12, Math.max(2, (sy - dy) / 4));
      const from = sy - stem;
      const to = dy + stem;
      const rise = Math.max(8, (from - to) / 2);
      edges.push({
        id: `${src.node.id}>${dstId}`,
        rank: edgeRank(src.node, dst.node),
        abandoned: src.node.state === "abandoned" || dst.node.state === "abandoned",
        path: `M ${sx} ${sy}L ${sx} ${from}C ${sx} ${from - rise} ${dx} ${to + rise} ${dx} ${to}L ${dx} ${dy}`,
      });
    }
  }
  return edges;
}

export function layoutChart(chart: RouteNode[], endless: boolean): ChartLayout {
  const rows = new Map<number, RouteNode[]>();
  for (const node of chart) {
    const row = rows.get(node.layer) ?? [];
    row.push(node);
    rows.set(node.layer, row);
  }
  const layers = [...rows.keys()].sort((a, b) => a - b);
  const maxCount = Math.max(1, ...[...rows.values()].map((row) => row.length));
  // build_chart：无尽模式固定按三列算图宽，列数变化不改画布（slay_command_ui.py:1108）。
  const width = Math.max(950, (endless ? ENDLESS_COLUMNS : maxCount) * LANE_GAP + 160);
  const layerGap = endless ? ENDLESS_LAYER_GAP : LAYER_GAP;
  const height = layers.length * layerGap + 125;
  const nodes = endless
    ? endlessNodes(layers, rows, width, height)
    : routeNodes(chart, layers, rows, width, height, layerGap);
  // :1127 把层标放在 (dp(8), dp(95+index*205))，与节点纵向居中（(165-35)/2+30=95）；
  // 层距按模式换成 205/235（Kivy 只有无尽模式会加层标，冒险模式沿用同一公式）。
  const labels = layers.map((layer, index) => ({
    layer,
    left: 8,
    top: height - (95 + index * layerGap + 35),
  }));
  return { width, height, nodes, edges: buildEdges(nodes), labels };
}
