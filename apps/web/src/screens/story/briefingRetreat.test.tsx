// @vitest-environment jsdom
/**
 * 战斗失败 / 意外退出后，关卡简报（Briefing）提供两个跳过钮，点了立刻结算本关，
 * 不用再点「开始任务」重开本关。
 *
 * 这一格只盯 UI 出口：结算由后端 session.py 的 skip_failed_battle 负责，
 * 失败状态由 briefing 帧的 failed 带过来（session.py 的 failed_mission）。
 */
import { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import briefingFixture from "../../fixtures/json/briefing.json";
import type { BriefingFrame } from "../../protocol/frames";
import { applyDisplay, DEFAULT_DISPLAY } from "../settings/display";
import { Briefing } from "./Briefing";

const { send } = vi.hoisted(() => ({ send: vi.fn(async () => undefined) }));
vi.mock("../../session/client", () => ({ useSession: () => ({ send, close: async () => undefined, status: "ready" }) }));

const RETREAT = "临阵退缩:跳过本关并获得全部奖励";
const ABANDON = "溜了溜了:跳过本关,但不获得奖励";

const briefingFrame: BriefingFrame = {
  ...(briefingFixture as unknown as BriefingFrame),
  event: "briefing",
  seq: 1,
  mission: 7,
  floorToken: -1,
  canSkip: false,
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
  vi.stubGlobal("fetch", async () => Response.json({ items: [] }));
  vi.stubGlobal("matchMedia", (media: string) => ({
    media, matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {},
  }));
  send.mockClear();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
  applyDisplay(DEFAULT_DISPLAY);
});

function render(node: ReactNode) {
  act(() => root.render(node));
}

function button(label: string) {
  return Array.from(host.querySelectorAll("button")).find((node) => node.textContent?.trim() === label);
}

describe("战斗失败后的关卡界面", () => {
  it.each([[RETREAT, true], [ABANDON, false]])("点「%s」立刻结算本关，不重新开始本关", (label, reward) => {
    render(<Briefing frame={{ ...briefingFrame, failed: true }} commander="raynor" send={send} />);
    const target = button(label);
    expect(target).toBeTruthy();
    act(() => target!.click());
    expect(send).toHaveBeenCalledExactlyOnceWith({
      action: "skip_failed_battle", mission: 7, reward, floorToken: -1,
    });
  });

  it("两个按钮同时在场，且不依赖「开始任务」", () => {
    render(<Briefing frame={{ ...briefingFrame, failed: true }} commander="raynor" send={send} />);
    expect(button(RETREAT)).toBeTruthy();
    expect(button(ABANDON)).toBeTruthy();
    expect(send).not.toHaveBeenCalled();
  });

  it.each([[undefined], [false]])("正常关卡（failed=%s）不出现这两个按钮", (failed) => {
    render(<Briefing frame={{ ...briefingFrame, failed }} commander="raynor" send={send} />);
    expect(button(RETREAT)).toBeUndefined();
    expect(button(ABANDON)).toBeUndefined();
    expect(button("开始任务")).toBeTruthy();
  });

  it("预览里的关卡不带失败标记，也不出现跳过钮", () => {
    render(<Briefing frame={{ ...briefingFrame, preview: true, failed: false }} commander="raynor" send={send} />);
    expect(button(RETREAT)).toBeUndefined();
    expect(button(ABANDON)).toBeUndefined();
  });
});

describe("星际争霸 II 显示模式", () => {
  it.each(["windowed", "borderless", "fullscreen"] as const)(
    "gameDisplayMode=%s：启动请求携带同一模式",
    (gameDisplayMode) => {
      applyDisplay({ ...DEFAULT_DISPLAY, gameDisplayMode });
      render(<Briefing frame={briefingFrame} commander="raynor" send={send} />);
      const start = button("开始任务");
      expect(start).toBeTruthy();
      act(() => start!.click());
      expect(send).toHaveBeenCalledExactlyOnceWith({
        action: "launch", mission: 7, displayMode: gameDisplayMode,
      });
    },
  );
});
