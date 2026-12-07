import { describe, expect, it } from "vitest";
import fixture from "../../fixtures/json/01-route.json";
import type { ChartNode } from "../../protocol/frames";
import { CenterOffset, NodeWidth, buildChart, chartSize, connectArc, routeIcon, splitFaction } from "./layout";

/**
 * 星图布局的自检（RouteChart.cs:107-174 的定位公式 + RouteChart.cs:137-150 的连线几何）。
 * 用 fixtures 的 route 帧当样本：7 个节点、5 层（layer 4/3/2/1/0）。
 */
const chart = fixture.chart as ChartNode[];

describe("buildChart（RouteChart.cs:107-174）", () => {
  it("高度 = 层数 × LayerPitch + 56，且不小于 360", () => {
    const model = buildChart(chart, 820);
    expect(model.layers).toHaveLength(5);
    expect(model.height).toBe(5 * 165 + 56);
    expect(buildChart([], 820).height).toBe(360);
  });

  it("最窄宽度 = 24 + 最宽一层的节点数 × (NodeWidth + 8)", () => {
    expect(buildChart(chart, 0).width).toBe(24 + 2 * (NodeWidth + 8));
    // 视口更宽时按视口算（RouteChart.cs:107 Math.max(minimumLaneWidth, width)）
    expect(buildChart(chart, 1400).width).toBe(1400);
  });

  it("同层节点不重叠，且都落在 [left+NodeWidth/2 …, right-NodeWidth/2] 内", () => {
    const model = buildChart(chart, 1400);
    for (const layer of model.layers) {
      const xs = layer.map((item) => item.x).sort((a, b) => a - b);
      for (let i = 1; i < xs.length; i++) expect(xs[i] - xs[i - 1]).toBeGreaterThanOrEqual(NodeWidth + 8);
      for (const x of xs) {
        expect(x - CenterOffset).toBeGreaterThanOrEqual(12);
        expect(x + NodeWidth - CenterOffset).toBeLessThanOrEqual(1400 - 12 + 0.001);
      }
    }
  });

  it("层级降序排在上方：layer 4 在最上、layer 0 在最下（RouteChart.cs:172）", () => {
    const model = buildChart(chart, 820);
    const y = (layer: number) => model.layers.find((row) => row[0].node.layer === layer)![0].y;
    expect(y(4)).toBeLessThan(y(0));
    expect(y(4)).toBe(63);
  });

  it("焦点行取最后一个 frontier 节点（RouteChart.cs:184-185）", () => {
    // fixture 里 frontier 的是 id 1(layer 0) 与 11(layer 1)，按下行遍历后停在 layer 0
    expect(buildChart(chart, 820).focusY).toBe(63 + 4 * 165);
  });

  it("连线只连帧里确实存在的 next，并按 done→非 locked 判为已走通", () => {
    const model = buildChart(chart, 820);
    // fixture 的 next：1→[11,12] 11→[2,13] 12→[13] 2→[14] 13→[14] 14→[21] 21→[] = 8 条
    expect(model.links).toHaveLength(8);
    expect(model.links.every((link) => link.travelled === false)).toBe(true);
    // 起点改成 done 后：1→11（open）算走过，1→12（locked）仍是不通的远方航线
    const done = chart.map((node) => (node.id === 1 ? { ...node, state: "done" as const } : node));
    const partial = buildChart(done, 820).links.filter((link) => link.from === 1);
    expect(partial.find((link) => link.to === 11)!.travelled).toBe(true);
    expect(partial.find((link) => link.to === 12)!.travelled).toBe(false);
  });

  it("chartSize 与 buildChart 同源", () => {
    const size = chartSize(chart, 820);
    expect(size.nodes).toHaveLength(7);
    expect(size.width).toBe(buildChart(chart, 820).width);
  });
});

describe("connectArc（RouteChart.cs:137-150）", () => {
  it("端点收在半径上、控制柄不超过 72", () => {
    const d = connectArc({ x: 100, y: 100 }, { x: 300, y: 430 });
    const numbers = d.replace(/[MC]/g, " ").trim().split(/\s+/).map(Number);
    expect(numbers).toHaveLength(8);
    const [sx, sy, c1x, c1y, c2x, c2y, ex, ey] = numbers;
    // 起点离圆心 43（NodeDiameter/2）
    expect(Math.hypot(sx - 100, sy - 100)).toBeCloseTo(43, 5);
    expect(Math.hypot(ex - 300, ey - 430)).toBeCloseTo(43, 5);
    // 控制柄长度 = min(72, |Δy|·0.44) = min(72, 330*0.44=145.2) = 72
    expect(Math.hypot(c1x - sx, c1y - sy)).toBeCloseTo(72, 5);
    expect(Math.hypot(c2x - ex, c2y - ey)).toBeCloseTo(72, 5);
  });
});

describe("routeIcon（RouteChart.cs:10-28）", () => {
  it("房间类节点用自己的图标", () => {
    expect(routeIcon("gift", "")).toBe("assets/icons/btn-ability-spearofadun-warpharmonization.png");
    expect(routeIcon("chest", "")).toBe("assets/icons/btn-ability-hornerhan-salvagebonus.png");
    expect(routeIcon("merchant", "")).toBe("assets/icons/btn-tips-mercenary.png");
    expect(routeIcon("mystery", "")).toBe("assets/icons/btn-ability-terran-scannersweep.png");
  });

  it("战斗节点去掉「 (Terran)」这类后缀后查星球表，查不到回落 planet_trev", () => {
    expect(routeIcon("battle", "完全不存在的世界")).toBe("assets/planets/planet_trev.png");
    expect(routeIcon("battle", "")).toBe("assets/planets/planet_trev.png");
  });
});

describe("splitFaction（RouteNode.cs:85-93）", () => {
  it("只在名字以（人类|异虫|星灵）收尾时拆行", () => {
    expect(splitFaction("解放日（人类）")).toEqual({ title: "解放日", faction: "人类" });
    expect(splitFaction("亡者之港 (异虫)")).toEqual({ title: "亡者之港", faction: "异虫" });
    expect(splitFaction("解放日（人类）· 加长")).toEqual({ title: "解放日（人类）· 加长", faction: null });
    expect(splitFaction("军需补给点")).toEqual({ title: "军需补给点", faction: null });
  });
});
