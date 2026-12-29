// @vitest-environment jsdom
/**
 * 战后奖励是可选的：「返回航线」始终存在，没领的奖励留在顶栏的 rewardsPending 里。
 *
 * 这一格只盯 UI 出口：胜利结算由后端保证，未领取的奖励由 route 帧的 rewardsPending 计数。
 */
import { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import routeFixture from "../../fixtures/json/01-route.json";
import type { RewardChoicesFrame, RouteFrame } from "../../protocol/frames";
import { Hud } from "../../ui/topbar";
import { Room } from "./Room";
import { RewardCards, type CardChoices } from "./RewardCards";

const { send } = vi.hoisted(() => ({ send: vi.fn(async () => undefined) }));
vi.mock("../../session/client", () => ({ useSession: () => ({ send, close: async () => undefined, status: "ready" }) }));

const reward: RewardChoicesFrame = {
  event: "choices", seq: 1, mission: 0, title: "部队招募", command: "reward",
  layout: "cards", unit: false, refresh: null,
  options: [{ id: "take-1", title: "机枪兵", description: "基础步兵。" }],
};

/** 阶层馈赠走 command="choose"（session.py:360-361），没有返回按钮。 */
const gift = {
  event: "choices", seq: 2, mission: 0, title: "阶层馈赠", command: "choose",
  layout: "cards", unit: false,
  options: [{ id: "page-1", title: "下一页", description: "" }],
} as unknown as CardChoices;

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
});

function render(node: ReactNode) {
  act(() => root.render(node));
}

function button(label: string) {
  return Array.from(host.querySelectorAll("button")).find((node) => node.textContent?.trim() === label);
}

describe("战后奖励不挡路", () => {
  it("奖励卡组带「返回航线」，点一下只是 refresh", () => {
    render(<RewardCards frame={reward} commander="raynor" send={send} />);
    const back = button("返回航线");
    expect(back).toBeTruthy();
    act(() => back!.click());
    expect(send).toHaveBeenCalledWith({ action: "refresh" });
  });

  it.each([1, 2])("战后有 %i 件物资时展示实际掉落并一次领取", (count) => {
    const options = [
      { id: "drug", title: "战时征用箱", description: "获得晶体矿和瓦斯。", group: "消耗品" },
      { id: "gear", title: "旧磁带", description: "训练速度提高。", group: "遗物" },
    ].slice(0, count);
    render(<RewardCards frame={{ ...reward, title: "战后军需补给", claimAll: true, options }} commander="raynor" send={send} />);
    for (const item of options) {
      expect(host.textContent).toContain(item.title);
      expect(host.textContent).toContain(item.description);
    }
    expect(button("选择科技")).toBeUndefined();
    expect(button("返回航线")).toBeTruthy();
    const take = button(count === 1 ? "领取补给" : "全部领取")!;
    act(() => take.click());
    expect(take.disabled).toBe(true);
    expect(send).toHaveBeenCalledExactlyOnceWith({ action: "reward", mission: 0, option: "drug" });
  });

  it("列表式奖励房间也带「返回航线」", () => {
    render(<Room frame={{ ...reward, layout: "list" }} commander="raynor" send={send} />);
    const back = button("返回航线");
    expect(back).toBeTruthy();
    act(() => back!.click());
    expect(send).toHaveBeenCalledWith({ action: "refresh" });
  });

  it("顶栏把仍待领取的奖励重新打开，且只发 reward 不带 option", () => {
    const frame = { ...(routeFixture as unknown as RouteFrame), rewardsPending: 2 };
    render(<Hud frame={frame} title="测试旅程" onMenu={() => undefined} />);
    const entry = button("战后奖励 2");
    expect(entry).toBeTruthy();
    act(() => entry!.click());
    expect(send).toHaveBeenCalledWith({ action: "reward" });
  });

  it("没有待领取奖励时不出现这条入口", () => {
    const frame = { ...(routeFixture as unknown as RouteFrame), rewardsPending: 0 };
    render(<Hud frame={frame} title="测试旅程" onMenu={() => undefined} />);
    expect(button("战后奖励 0")).toBeUndefined();
  });
});

describe("其它卡片帧保持原样", () => {
  it("阶层馈赠没有「返回航线」（它必须选满三件）", () => {
    render(<RewardCards frame={gift} commander="raynor" send={send} />);
    expect(button("返回航线")).toBeUndefined();
  });
});
