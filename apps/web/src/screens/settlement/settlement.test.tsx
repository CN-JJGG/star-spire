// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Frame, SettlementFrame } from "../../protocol/frames";
import { frames } from "../../session/store";
import { SettlementBridge } from "../../shell/SettlementBridge";

const settlement: SettlementFrame = {
  event: "settlement",
  seq: 30,
  commander: "raynor",
  mission: 7,
  title: "解放日",
  sector: "第 1 区域",
  floor: 3,
  boss: false,
  risk: true,
  reward: 120,
  credits: 1354,
  battles: 3,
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

async function mount() {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={["/session/run-1/route"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/session/:run/route" element={<div data-screen="route" />} />
          <Route path="/session/:run/story" element={<div data-screen="story" />} />
        </Routes>
        <SettlementBridge />
      </MemoryRouter>,
    );
  });
}

it("settlement 帧弹出单关结算页，显示明细并可用「继续」关闭", async () => {
  await mount();
  expect(host.textContent).not.toContain("关卡结算");

  await act(async () => {
    frames.push({ ...settlement } as Frame);
  });
  const text = host.textContent ?? "";
  expect(text).toContain("关卡结算");
  expect(text).toContain("胜利");
  expect(text).toContain("解放日");
  expect(text).toContain("第 1 区域 · 第 3 层");
  expect(text).toContain("高危战斗");
  expect(text).toContain("+120 军费");
  expect(text).toContain("1354");
  expect(text).toContain("3 场");
  expect(host.querySelector(".ss-settlement-layer")).not.toBeNull();

  const button = host.querySelector<HTMLButtonElement>(".ss-settlement__actions button");
  expect(button?.textContent).toContain("继续");
  await act(async () => button?.click());
  expect(host.querySelector(".ss-settlement-layer")).toBeNull();
});

it("无奖励跳关的结算页显示「无奖励」而不是 +0 军费", async () => {
  await mount();
  await act(async () => {
    frames.push({ ...settlement, reward: 0, played: false } as Frame);
  });
  const text = host.textContent ?? "";
  expect(text).toContain("无奖励");
  expect(text).not.toContain("+0 军费");
});

it("战后有待领取奖励时「继续」变成「领取奖励」，新结算帧会重新弹出", async () => {
  await mount();
  await act(async () => {
    frames.push({ ...settlement } as Frame);
    frames.push({ event: "choices", seq: 31, command: "reward", mission: 0, title: "战后补给", options: [], layout: "cards", unit: false, refresh: null } as unknown as Frame);
  });
  expect(host.querySelector(".ss-settlement__actions button")?.textContent).toContain("领取奖励");

  await act(async () => host.querySelector<HTMLButtonElement>(".ss-settlement__actions button")?.click());
  expect(host.querySelector(".ss-settlement-layer")).toBeNull();

  await act(async () => {
    frames.push({ ...settlement, seq: 40, title: "玛萨拉" } as Frame);
  });
  expect(host.textContent).toContain("玛萨拉");
  expect(host.querySelector(".ss-settlement-layer")).not.toBeNull();
});
