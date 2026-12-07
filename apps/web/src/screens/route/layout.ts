import missionPlanets from "../../../public/theme/mission-planets.json";
import type { ChartNode } from "../../protocol/frames";

/**
 * 星图的纯布局层（RouteChart.cs:107-174 + RouteNode.cs:9-16），**不引 React**，好让 layout.test.ts 直接断言。
 * 组件在 Chart.tsx / Node.tsx；这里只放常量、定位、连线几何与图标映射。
 */

/* ───────────── RouteNode.cs:9-16 尺寸 ───────────── */

export const NodeDiameter = 86;
const StatusWidth = 49;
const NameWidth = 108;
export const NodeWidth = StatusWidth + NodeDiameter + NameWidth + 2;
/** RouteNode.cs:12 —— 连线端点落在圆心 */
export const CenterOffset = StatusWidth + NodeDiameter / 2 + 1;
/** RouteChart.cs:159 —— 层间距 */
export const LayerPitch = 165;

/** RouteChart.cs:8 —— Theme/mission-planets.json（world → 星球图），由 scripts/sync-assets.py 挂到 public/theme */
const PLANETS: Record<string, string> = missionPlanets as Record<string, string>;

/**
 * RouteChart.cs:10-28 —— kind → slay_assets 相对路径。
 * 本机没有 slay_assets 图集：AssetImage 把 404 换成同尺寸占位，
 * 与源码里的 `File.Exists(path) ? ReadArt(path) : Stars` 等价（RouteChart.cs:24）。
 */
export function routeIcon(kind: string, missionWorld: string): string {
  const world = missionWorld.replace(/\((Terran|Zerg|Protoss)\)$/, "").trimEnd();
  const file =
    kind === "gift"
      ? "icons/btn-ability-spearofadun-warpharmonization.png"
      : kind === "chest"
        ? "icons/btn-ability-hornerhan-salvagebonus.png"
        : kind === "merchant"
          ? "icons/btn-tips-mercenary.png"
          : kind === "event"
            ? "icons/btn-ability-terran-scannersweep-color.png"
            : kind === "unknown" || kind === "mystery"
              ? "icons/btn-ability-terran-scannersweep.png"
              : "planets/" + (PLANETS[world] ?? "planet_trev.png");
  return "assets/" + file;
}

/** RouteHud.cs:64 —— dockRace：只有 protoss / zerg 保留，其余一律 terran（提示框皮肤与底部导航共用） */
export function dockRace(race: string | null | undefined): "terran" | "zerg" | "protoss" {
  return race === "protoss" || race === "zerg" ? race : "terran";
}

/* ───────────── RouteChart.cs:107-124 ArrangeChart ───────────── */

export interface Placed {
  node: ChartNode;
  /** 圆心 x（Canvas.SetLeft = x - CenterOffset） */
  x: number;
  y: number;
  fraction: number;
}
export interface Link {
  from: number;
  to: number;
  d: string;
  travelled: boolean;
}
export interface Model {
  width: number;
  height: number;
  nodes: Placed[];
  links: Link[];
  /** RouteChart.cs:159-166 —— 按层索引找悬停节点 */
  layers: Placed[][];
  focusY: number;
}

/** RouteChart.cs:137-150 ConnectArc —— 从两颗环的相向象限出入，控制柄不超过 72 */
export function connectArc(from: { x: number; y: number }, to: { x: number; y: number }): string {
  const deltaX = to.x - from.x;
  const deltaY = to.y - from.y;
  const vertical = Math.sign(deltaY) || 1;
  const angle = Math.atan2(deltaX, Math.max(1, Math.abs(deltaY))) * 0.52;
  const tx = Math.sin(angle);
  const ty = vertical * Math.cos(angle);
  const radius = NodeDiameter / 2;
  const start = { x: from.x + tx * radius, y: from.y + ty * radius };
  const end = { x: to.x - tx * radius, y: to.y - ty * radius };
  const handle = Math.min(72, Math.abs(end.y - start.y) * 0.44);
  const c1 = { x: start.x + tx * handle, y: start.y + ty * handle };
  const c2 = { x: end.x - tx * handle, y: end.y - ty * handle };
  return `M ${start.x} ${start.y} C ${c1.x} ${c1.y} ${c2.x} ${c2.y} ${end.x} ${end.y}`;
}

export function buildChart(chart: ChartNode[], viewportWidth: number): Model {
  /** RouteChart.cs:172 —— 按 layer 降序；每层先按 lane 取，再按 fraction 排（RouteChart.cs:197） */
  const grouped = new Map<number, ChartNode[]>();
  for (const node of chart) {
    const list = grouped.get(node.layer);
    if (list) list.push(node);
    else grouped.set(node.layer, [node]);
  }
  const rows = [...grouped.entries()].sort((a, b) => b[0] - a[0]).map(([, nodes]) => nodes);

  /** RouteChart.cs:171 —— 高度与最小车道宽 */
  const height = Math.max(360, rows.length * LayerPitch + 56);
  const widest = rows.reduce((max, row) => Math.max(max, row.length), 0);
  const minimumLaneWidth = 24 + widest * (NodeWidth + 8);
  const width = Math.max(minimumLaneWidth, viewportWidth);
  /** RouteChart.cs:108 */
  const left = CenterOffset + 12;
  const right = width - (NodeWidth - CenterOffset) - 12;

  const nodes: Placed[] = [];
  const layers: Placed[][] = [];
  let focusY = 0;

  rows.forEach((row, index) => {
    const y = 63 + index * LayerPitch;
    const sized = row
      .slice()
      .sort((a, b) => a.lane - b.lane)
      .map((node, col) => ({
        node,
        y,
        fraction: node.x == null ? (col + 0.5) / row.length : Math.min(1, Math.max(0, node.x)),
        x: 0,
      }));
    sized.sort((a, b) => a.fraction - b.fraction);
    let previous = left - NodeWidth - 8;
    sized.forEach((item, position) => {
      const maxX = right - (sized.length - position - 1) * (NodeWidth + 8);
      item.x = Math.min(maxX, Math.max(previous + NodeWidth + 8, left + (right - left) * item.fraction));
      previous = item.x;
    });
    /** RouteChart.cs:184-185 —— frontier（缺字段时退回 open）落在这一行，用于自动定位 */
    for (const item of sized) if (item.node.frontier ?? item.node.state === "open") focusY = item.y;
    layers.push(sized);
    nodes.push(...sized);
  });

  const byId = new Map(nodes.map((item) => [item.node.id, item]));
  const links: Link[] = [];
  for (const item of nodes) {
    for (const nextId of item.node.next) {
      const target = byId.get(nextId);
      if (!target) continue;
      links.push({
        from: item.node.id,
        to: target.node.id,
        d: connectArc(item, target),
        /** RouteChart.cs:199 —— from 已完成且 to 不是 locked 才算走过的航线 */
        travelled: item.node.state === "done" && target.node.state !== "locked",
      });
    }
  }
  return { width, height, nodes, links, layers, focusY };
}

/** RouteChart.cs:171-174 —— 星图内容的天然宽高与节点坐标（其它屏按它摆节点） */
export function chartSize(chart: ChartNode[], viewportWidth: number) {
  const model = buildChart(chart, viewportWidth);
  return { width: model.width, height: model.height, nodes: model.nodes, focusY: model.focusY };
}

/** RouteNode.cs:85-93 —— 名字末尾「（人类 | 异虫 | 星灵）」拆成第二行；只有整个名字以它结尾才拆 */
export function splitFaction(name: string): { title: string; faction: string | null } {
  const suffix = Math.max(name.lastIndexOf("（"), name.lastIndexOf("("));
  const tail = name.slice(suffix + 1, -1);
  const closes = name.endsWith("）") || name.endsWith(")");
  const hasFaction = suffix > 0 && closes && (tail === "人类" || tail === "异虫" || tail === "星灵");
  return hasFaction ? { title: name.slice(0, suffix).trimEnd(), faction: tail } : { title: name, faction: null };
}
