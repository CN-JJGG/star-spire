// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import routeFixture from "../../fixtures/json/01-route.json";
import type { Frame, RouteFrame, VictoryFrame } from "../../protocol/frames";
import { frames } from "../../session/store";
import { FrameRouter } from "../../shell/FrameRouter";
import { routeFrame } from "../../shell/frameRoutes";
import VictoryScreen from "./index";

// 主线前三位初始可用：任意一位初始指挥官通关都会解锁蒙斯克，结算屏才有「解锁新指挥官」。
const victory: VictoryFrame = {
  event: "victory",
  seq: 9,
  commander: "artanis",
  mode: "expedition",
  name: "解放之旅",
  seed: 42,
  difficulty: "hard",
  battles: 17,
  bosses: 4,
  credits: 1234,
  durationSeconds: 3661,
  played: true,
};

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  vi.stubGlobal("fetch", async (url: string) => {
    if (String(url).includes("/api/progression")) {
      return Response.json({ clears: { artanis: 1 }, cleared: ["artanis"], unlocked: ["raynor", "kerrigan", "artanis", "mengsk"] });
    }
    return Response.json({});
  });
  frames.reset();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

async function mountVictory() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/session/run-1/victory"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/session/:run/victory" element={<VictoryScreen />} />
        </Routes>
      </MemoryRouter>,
    );
  });
}

it("victory 帧切到通关结算画面", () => {
  expect(routeFrame(victory as unknown as Frame, { screen: "route", overlay: null })?.screen).toBe("victory");
});

function Where() {
  const location = useLocation();
  return <span data-path={location.pathname} />;
}

it("FrameRouter 收到 victory 帧跳到结算屏，之后到来的星图帧不会把玩家拉走", async () => {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/session/run-1/route"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/session/:run/route" element={<Where />} />
          <Route path="/session/:run/victory" element={<Where />} />
        </Routes>
        <FrameRouter />
      </MemoryRouter>,
    );
  });
  act(() => frames.push({ ...(routeFixture as unknown as RouteFrame), seq: 1 } as Frame));
  await act(async () => { await Promise.resolve(); });
  expect(host.querySelector("[data-path]")?.getAttribute("data-path")).toBe("/session/run-1/route");

  act(() => frames.push({ ...victory } as Frame));
  await act(async () => { await Promise.resolve(); });
  expect(host.querySelector("[data-path]")?.getAttribute("data-path")).toBe("/session/run-1/victory");

  // 通关后会话还会推来星图帧（空星图）：结算屏应当停住不动。
  act(() => frames.push({ ...(routeFixture as unknown as RouteFrame), event: "route", seq: 12 } as Frame));
  await act(async () => { await Promise.resolve(); });
  expect(host.querySelector("[data-path]")?.getAttribute("data-path")).toBe("/session/run-1/victory");
});

it("通关结算显示统计并提示解锁下一位指挥官", async () => {
  await mountVictory();
  expect(host.textContent).toContain("本轮通关结算已结束");

  await act(async () => {
    frames.push({ ...victory } as Frame);
  });
  await act(async () => {
    await Promise.resolve();
  });

  const text = host.textContent ?? "";
  expect(text).toContain("阿塔尼斯");
  expect(text).toContain("冒险模式");
  expect(text).toContain("困难");
  expect(text).toContain("17");
  expect(text).toContain("1234");
  expect(text).toContain("1 小时 1 分");
  expect(text).toContain("解锁新指挥官");
  expect(text).toContain("蒙斯克");
});

it("作弊跳关（played=false）通关同样提示解锁指挥官", async () => {
  await mountVictory();
  await act(async () => {
    frames.push({ ...victory, played: false } as Frame);
  });
  await act(async () => {
    await Promise.resolve();
  });
  const text = host.textContent ?? "";
  expect(text).toContain("解锁新指挥官");
  expect(text).toContain("蒙斯克");
  expect(text).not.toContain("未计入解锁条件");
});
