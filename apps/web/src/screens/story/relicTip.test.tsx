// @vitest-environment jsdom
/**
 * 事件遗物悬停说明（RelicTip）的针对性验证：
 * 1) ref key 的判据只有 `item:relic::`；
 * 2) EventText 的 ref 按钮把悬停 / 聚焦接到同一份绑定上（含 aria-describedby），非遗物 ref 不动；
 * 3) useRelicTip 只发一次 event_detail（source="hover"），帧回来用 DataList 列具体效果；
 * 4) 会话级 DetailBridge 不把悬停要来的详情帧当成点击详情去开浮窗。
 */
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { Action } from "../../protocol/actions";
import type { EventDetailFrame, Frame } from "../../protocol/frames";
import { frames } from "../../session/store";
import { overlay } from "../../ui";
import { EventText, type RefTipBinding } from "./parts";
import { RELIC_TIP_ID, RelicTipCard, isEventRelic, useRelicTip } from "./RelicTip";
import StoryScreen from "./index";
import { DetailBridge } from "../../shell/DetailBridge";

const send = vi.hoisted(() => vi.fn((_action: Action) => Promise.resolve()));

vi.mock("../../session/client", () => ({ useSession: () => ({ send, status: "live" }) }));
vi.mock("../../session/http", () => ({ api: { journeys: () => Promise.resolve({ items: [] }) } }));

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

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  frames.reset();
  send.mockClear();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  document.body.innerHTML = "";
});

/** 悬停 / 聚焦都是 React 的合成事件：鼠标走 mouseover，键盘走 focus（jsdom 的 focus() 会发 focusin）。 */
function hover(el: Element) {
  act(() => {
    el.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
  });
}
function unhover(el: Element) {
  act(() => {
    el.dispatchEvent(new MouseEvent("mouseout", { bubbles: true }));
  });
}

const tooltip = () => document.querySelector('[role="tooltip"]');

const hoverFrame = (seq: number): EventDetailFrame => ({
  event: "event_detail",
  seq,
  key: "item:relic::snake_bite",
  source: "hover",
  title: "蛇咬!?",
  description: "选择所有部队也会选中工人。你的单位攻击速度 +5%，造成的伤害提高 15%。",
  quality: 7,
  icon: null,
  related: [],
});

describe("isEventRelic", () => {
  it("只认 item:relic:: 打头的 key", () => {
    expect(isEventRelic("item:relic::snake_bite")).toBe(true);
    expect(isEventRelic("item:Colossus")).toBe(false);
    expect(isEventRelic("item:potion::combat_1")).toBe(false);
    expect(isEventRelic("")).toBe(false);
  });
});

describe("EventText 的 ref 悬停接线", () => {
  const MARKUP = "获得事件遗物：[ref=item:relic::snake_bite]蛇咬!?[/ref]，另有[ref=item:Colossus]巨像[/ref]";

  function bind(openKey: string | null = null) {
    const binding = { openKey, describedBy: RELIC_TIP_ID, show: vi.fn(), hide: vi.fn(), enabled: isEventRelic };
    return binding satisfies RefTipBinding;
  }

  it("遗物 ref 悬停 / 移出 / 聚焦 / 失焦都接到绑定上", () => {
    const binding = bind();
    act(() => root.render(<EventText markup={MARKUP} size={16} refTip={binding} />));
    const [relic, unit] = Array.from(host.querySelectorAll<HTMLButtonElement>("button[data-ref]"));

    expect(relic.dataset.ref).toBe("item:relic::snake_bite");
    hover(relic);
    expect(binding.show).toHaveBeenCalledTimes(1);
    expect(binding.show.mock.calls[0][0]).toBe("item:relic::snake_bite");
    expect(binding.show.mock.calls[0][1]).toBe("蛇咬!?");

    unhover(relic);
    expect(binding.hide).toHaveBeenCalledTimes(1);

    act(() => relic.focus());
    expect(binding.show).toHaveBeenCalledTimes(2);
    act(() => relic.blur());
    expect(binding.hide).toHaveBeenCalledTimes(2);

    // 单位链接不是事件遗物：悬停不触发说明
    hover(unit);
    unhover(unit);
    expect(binding.show).toHaveBeenCalledTimes(2);
    expect(binding.hide).toHaveBeenCalledTimes(2);
  });

  it("展开时只有那一项挂 aria-describedby，且 ref 本身是 tab 焦点（原生 button）", () => {
    act(() => root.render(<EventText markup={MARKUP} size={16} refTip={bind("item:relic::snake_bite")} />));
    const [relic, unit] = Array.from(host.querySelectorAll<HTMLButtonElement>("button[data-ref]"));
    expect(relic.getAttribute("aria-describedby")).toBe(RELIC_TIP_ID);
    expect(unit.hasAttribute("aria-describedby")).toBe(false);
    expect(relic.tagName).toBe("BUTTON");
    expect(relic.type).toBe("button");
  });

  it("没有绑定时（详情浮窗里的正文）ref 仍可点，但不出说明", () => {
    const onRef = vi.fn();
    act(() => root.render(<EventText markup={MARKUP} size={16} onRef={onRef} />));
    const [relic] = Array.from(host.querySelectorAll<HTMLButtonElement>("button[data-ref]"));
    hover(relic);
    expect(tooltip()).toBeNull();
    act(() => relic.click());
    expect(onRef).toHaveBeenCalledWith("item:relic::snake_bite");
  });
});

describe("useRelicTip + RelicTipCard", () => {
  function Harness({ sender }: { sender: (action: Action) => Promise<void> }) {
    const { tip, detail, bind } = useRelicTip(sender);
    return (
      <>
        <EventText markup="获得事件遗物：[ref=item:relic::snake_bite]蛇咬!?[/ref]" size={16} refTip={bind} />
        {tip ? <RelicTipCard tip={tip} detail={detail} /> : null}
      </>
    );
  }

  const mount = () => act(() => root.render(<Harness sender={(action) => send(action)} />));

  it("悬停只问一次协议，帧回来就用 DataList 列品质与效果", () => {
    mount();
    const relic = host.querySelector<HTMLButtonElement>("button[data-ref]")!;
    hover(relic);

    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith({ action: "event_detail", key: "item:relic::snake_bite", source: "hover" });

    // 请求在飞：卡片先出来，效果行明说还在读
    const pending = tooltip()!;
    expect(pending.id).toBe(RELIC_TIP_ID);
    expect(pending.getAttribute("data-loaded")).toBe("false");
    expect(pending.textContent).toContain("正在读取效果…");
    expect(relic.getAttribute("aria-describedby")).toBe(RELIC_TIP_ID);

    act(() => frames.push(hoverFrame(1) as Frame));
    const loaded = tooltip()!;
    expect(loaded.getAttribute("data-loaded")).toBe("true");
    // DataList：标签 / 值两列（monohud 的 dt/dd）
    const labels = Array.from(loaded.querySelectorAll("dt")).map((n) => n.textContent);
    expect(labels).toEqual(["品质", "效果"]);
    const values = Array.from(loaded.querySelectorAll("dd")).map((n) => n.textContent ?? "");
    expect(values[0]).toBe("事件遗物");
    expect(values[1]).toContain("攻击速度 +5%");
    expect(values[1]).toContain("伤害提高 15%");
    expect(loaded.textContent).toContain("蛇咬!?");
  });

  it("同一件遗物第二次悬停不再发请求（缓存）", () => {
    mount();
    const relic = host.querySelector<HTMLButtonElement>("button[data-ref]")!;
    hover(relic);
    act(() => frames.push(hoverFrame(1) as Frame));
    unhover(relic);
    expect(tooltip()).toBeNull();
    hover(relic);
    expect(send).toHaveBeenCalledTimes(1);
    expect(tooltip()!.getAttribute("data-loaded")).toBe("true");
  });

  it("点击要来的详情（没有 source）不进悬停缓存", () => {
    mount();
    const relic = host.querySelector<HTMLButtonElement>("button[data-ref]")!;
    hover(relic);
    act(() => frames.push({ ...hoverFrame(1), source: "" } as Frame));
    expect(tooltip()!.getAttribute("data-loaded")).toBe("false");
  });
});

describe("story 屏：悬停帧不开浮窗", () => {
  const choicesFrame = {
    event: "choices",
    seq: 1,
    mission: 1004,
    title: "巨大的蛇形生物",
    scene: "event",
    preview: false,
    art: "event_giant_snake.png",
    story: "前方盘着一条[shake]巨大的蛇形生物[/shake]。",
    options: [
      {
        id: "c",
        title: "掰下一些东西",
        description: "[color=94D8B6]获得事件遗物：[ref=item:relic::snake_bite]蛇咬!?[/ref][/color]",
        available: true,
      },
    ],
  };

  const routeFrame = {
    event: "route",
    seq: 3,
    commander: "raynor",
    running: false,
    missions: [],
    nodes: [],
    edges: [],
    chart: {},
    credits: 350,
    floor: 1,
    sector: 1,
    sectors: [],
    nextSector: null,
    canNextSector: false,
    sectorTitles: [],
    freeSelect: false,
    support: { used: 0, max: 6 },
    inventory: {},
  };

  it("hover 帧只是说明，点击的详情照旧开浮窗", () => {
    const push = vi.spyOn(overlay, "push");
    act(() =>
      root.render(
        <MemoryRouter initialEntries={["/session/2026-12-10T21-00-00_raynor_4471/story"]}>
          <Routes>
            <Route path="/session/:run/story" element={<><StoryScreen /><DetailBridge /></>} />
          </Routes>
        </MemoryRouter>,
      ),
    );
    act(() => frames.push(choicesFrame as unknown as Frame));
    const relic = host.querySelector<HTMLButtonElement>('button[data-ref="item:relic::snake_bite"]')!;
    expect(relic).toBeTruthy();

    // 悬停在事件正文 / 选项里 → 发一条 source="hover" 的请求
    hover(relic);
    expect(send).toHaveBeenCalledWith({ action: "event_detail", key: "item:relic::snake_bite", source: "hover" });

    // 选项说明里的链接嵌在选项按钮里：点链接只问详情，不该顺带选中这一项
    act(() => relic.click());
    expect(send).toHaveBeenCalledWith({ action: "event_detail", key: "item:relic::snake_bite" });
    expect(send.mock.calls.some(([action]) => action.action === "choose")).toBe(false);

    // 事件收尾（route 帧盖掉场景）之后，悬停帧不该突然弹出一扇浮窗
    act(() => frames.push(hoverFrame(2) as Frame));
    act(() => frames.push(routeFrame as unknown as Frame));
    expect(push.mock.calls.filter(([entry]) => String(entry.payload).startsWith("event-detail:"))).toHaveLength(0);

    // 同一个 key 的点击详情（没有 source）仍按原语义开浮窗
    act(() => frames.push({ ...hoverFrame(4), source: "" } as Frame));
    expect(push.mock.calls.filter(([entry]) => String(entry.payload).startsWith("event-detail:"))).toHaveLength(1);
    push.mockRestore();
  });
});
