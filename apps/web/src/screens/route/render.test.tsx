// @vitest-environment jsdom
import { act } from "react-dom/test-utils";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import fixture from "../../fixtures/json/01-route.json";
import shopFixture from "../../fixtures/json/shop.json";
import { SessionProvider } from "../../session/client";
import { frames } from "../../session/store";
import type { Frame, RouteFrame } from "../../protocol/frames";
import RouteScreen from "./index";

/**
 * 冒烟：星图屏必须能「无帧（连接中）」和「有 route 帧」两种状态各挂载一遍而不抛。
 * 只验结构与 props 接线：ResizeObserver / matchMedia 在 jsdom 里没有，这里补最小桩。
 */
beforeAll(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia;
});

let root: Root | null = null;
let host: HTMLDivElement;

beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root?.unmount());
  host.remove();
  root = null;
});

function mount() {
  act(() => {
    root!.render(
      <MemoryRouter initialEntries={["/session/2026-12-05T21-42-10_raynor_4471/route"]}>
        <SessionProvider run="2026-12-05T21-42-10_raynor_4471">
          <RouteScreen />
        </SessionProvider>
      </MemoryRouter>,
    );
  });
  return host.textContent ?? "";
}

describe("星图屏冒烟", () => {
  it("没有 route 帧时显示连接中与加载进度条，不抛", () => {
    frames.reset();
    mount();
    expect(host.textContent).toContain("正在连接本局群岛服务器");
    expect(host.querySelector('[role="progressbar"]')).not.toBeNull();
  });

  it("收到 loading 帧时显示阶段与百分比", () => {
    mount();
    act(() => frames.push({ event: "loading", seq: 1, stage: "正在读取旅程存档", percent: 52 }));
    expect(host.textContent).toContain("正在读取旅程存档");
    expect(host.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow")).toBe("52");
  });

  it("启动中显示编译子步骤和确定进度条", () => {
    mount();
    act(() => frames.push({ ...(fixture as unknown as RouteFrame), seq: 1, running: true }));
    act(() => frames.push({
      event: "launch_status", seq: 2, stage: "正在准备地图和模组", cancelToken: "job", elapsed: 7,
      detail: "模组 2/3 · ArchipelagoPlayer.SC2Mod", current: 2, total: 4,
    }));
    const panel = host.querySelector(".ck-battle")?.textContent;
    expect(panel).toContain("正在准备地图和模组 · 已等待 7 秒");
    expect(panel).toContain("模组 2/3 · ArchipelagoPlayer.SC2Mod");
    const meter = host.querySelector(".ck-battle [role=\"progressbar\"]");
    expect(meter?.getAttribute("aria-valuenow")).toBe("2");
    expect(meter?.getAttribute("aria-valuemax")).toBe("4");
  });

  it("准备期间可取消，启动游戏后立即收回取消按钮，进入战斗后恢复原提示", () => {
    mount();
    const route = fixture as unknown as RouteFrame;
    act(() => frames.push({ ...route, seq: 1, running: true }));
    act(() => frames.push({ event: "launch_status", seq: 2, stage: "正在准备地图和模组", cancelToken: "job", elapsed: 25 }));
    const panel = () => host.querySelector(".ck-battle")?.textContent;
    expect(panel()).toContain("正在准备地图和模组 · 已等待 25 秒");
    expect(panel()).toContain("取消启动");
    expect(panel()).not.toContain("战斗进行中");
    act(() => frames.push({ event: "launch_status", seq: 3, stage: "正在启动星际2并连接本地接口" }));
    expect(panel()).not.toContain("取消启动");
    act(() => frames.push({ event: "launch_status", seq: 4, stage: "" }));
    expect(panel()).toContain("战斗进行中");
    act(() => frames.push({ ...route, seq: 5, running: false }));
    expect(panel()).toBeUndefined();
  });

  it("凯瑞甘在没有待处置星球时仍可进入利维坦", () => {
    mount();
    act(() => frames.push({ ...(fixture as unknown as RouteFrame), seq: 1, commander: "kerrigan", leviathanPending: 0 }));
    const buttons = Array.from(host.querySelectorAll(".ss-dock__cell button"));
    const fleet = buttons.find((node) => node.textContent?.includes("利维坦"));
    expect(fleet).toBeDefined();
    expect(fleet?.hasAttribute("disabled")).toBe(false);
    expect(buttons.some((node) => node.textContent?.includes("凯瑞甘进化腔"))).toBe(true);
  });

  it("有 route 帧时把顶栏、节点、连线、RaceDock 都挂出来", () => {
    // SessionProvider 挂载时会 frames.reset()（client.tsx:35），所以帧要在挂载之后再推
    mount();
    act(() => frames.push({ ...(fixture as unknown as RouteFrame), seq: 1 } as Frame));
    const text = host.textContent ?? "";
    // 顶栏（RouteHud.cs）
    expect(text).toContain("第 1 层");
    expect(text).toContain("菜单");
    expect(text).toContain("支援 2/6");
    expect(text).toContain("350");
    // 节点（RouteNode.cs）：状态列 + 名字
    expect(text).toContain("可选");
    expect(text).toContain("未解锁");
    expect(text).toContain("初始馈赠");
    expect(text).toContain("自由之翼：解放日");
    // 连线（RouteChart.cs:193-205 的 SVG path）+ 扇区条 + RaceDock（xaml:470）
    expect(host.querySelectorAll("svg path").length).toBeGreaterThan(0);
    expect(text).toContain("帝国领地");
    expect(text).toContain("星图");
    expect(text).toContain("军备库");
    expect(text).toContain("佣兵事务所");
  });

  it("商店帧之后用新的 route 帧显示已完成关卡", () => {
    mount();
    const route = fixture as unknown as RouteFrame;
    act(() => frames.push({ ...route, seq: 1 }));
    act(() => frames.push({ ...shopFixture, event: "shop", seq: 2 } as Frame));
    act(() => frames.push({
      ...route,
      seq: 3,
      missions: route.missions.filter((mission) => mission.id !== 11),
      chart: route.chart.map((node) => node.id === 11 ? { ...node, state: "done" as const, frontier: false } : node),
    }));

    const completed = host.querySelector<HTMLButtonElement>('[aria-label="自由之翼：解放日，已完成，节点"]');
    expect(completed?.disabled).toBe(true);
    expect(host.querySelector('[aria-label="自由之翼：解放日，未解锁，节点"]')).toBeNull();
    expect(host.querySelector('[aria-label="自由之翼：恶魔游乐场，未解锁，节点"]')).not.toBeNull();
  });

  it("旧版 route 帧中的发行记录提示不再显示", () => {
    mount();
    const legacyFrame = { ...fixture, seq: 1, outdated: true, dataIssue: "地图版本记录缺失或损坏" };
    act(() => frames.push(legacyFrame as unknown as RouteFrame));
    expect(host.textContent).toContain("第 1 层");
    expect(host.textContent).not.toContain(legacyFrame.dataIssue);
  });
});
