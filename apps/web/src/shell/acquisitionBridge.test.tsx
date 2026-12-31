// @vitest-environment jsdom
import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import type { AcquiredEntry, AcquiredFrame, Frame, RouteFrame } from "../protocol/frames";
import { frames } from "../session/store";
import { AcquisitionBridge } from "./AcquisitionBridge";
import { acquisitionQueue } from "./acquisitionQueue";

beforeAll(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  frames.reset();
  acquisitionQueue.reset();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  frames.reset();
  acquisitionQueue.reset();
});

const entry = (id: string, name = id, kind: AcquiredEntry["kind"] = "item"): AcquiredEntry => ({ id, kind, name });

const acquired = (batch: string, seq: number, items: AcquiredEntry[]): AcquiredFrame => ({
  event: "acquired",
  seq,
  batch,
  items,
});

/** 星图帧：桥只读 running，其余字段测试里用不上。 */
const route = (seq: number, running: boolean): Frame =>
  ({ event: "route", seq, running }) as unknown as RouteFrame;

const modal = () => host.querySelector(".ss-acq-root");
const titles = () => [...host.querySelectorAll(".ss-acq-card__name")].map((n) => n.textContent);

const push = (frame: Frame) => act(() => frames.push(frame));
const confirm = () =>
  act(() => {
    host.querySelector<HTMLButtonElement>(".ss-acq-confirm")?.click();
  });
const escape = () =>
  act(() => {
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true }));
  });

const mount = () =>
  act(() => {
    root.render(
      <StrictMode>
        <AcquisitionBridge />
      </StrictMode>,
    );
  });

describe("AcquisitionBridge", () => {
  it("一帧一窗：同批的所有条目在同一次弹窗里列完，确认后出队", () => {
    mount();
    expect(modal()).toBeNull();

    push(acquired("b1", 1, [entry("tech-1", "步兵武器等级 2", "tech"), entry("relic-1", "玉护符", "relic")]));

    expect(modal()).not.toBeNull();
    expect(titles()).toEqual(["步兵武器等级 2", "玉护符"]);
    expect(host.querySelectorAll(".ss-acq-card")).toHaveLength(2);

    confirm();
    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(0);
  });

  it("多批按到达顺序一窗一窗过（FIFO），确认与 Esc 都能出队", () => {
    mount();
    push(acquired("b1", 1, [entry("a", "第一批")]));
    push(acquired("b2", 2, [entry("b", "第二批")]));
    push(acquired("b3", 3, [entry("c", "第三批")]));

    expect(titles()).toEqual(["第一批"]);
    confirm();
    expect(titles()).toEqual(["第二批"]);
    escape();
    expect(titles()).toEqual(["第三批"]);
    confirm();
    expect(modal()).toBeNull();
  });

  it("挂载时不做初始 consume：已在 store.last 的旧 acquired 帧不补弹", () => {
    // 桥还没挂就已经到过一帧（例如上一轮屏幕留下的 last）。
    frames.push(acquired("b-old", 1, [entry("old", "旧批次")]) as Frame);
    mount();

    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(0);

    // 之后新来的批次照常弹。
    push(acquired("b-new", 2, [entry("new", "新批次")]));
    expect(titles()).toEqual(["新批次"]);
  });

  it("重挂载不重放 store.latest 里的旧帧，也不把已确认的批次弹回来", () => {
    mount();
    push(acquired("b1", 1, [entry("a", "第一批")]));
    confirm();
    expect(modal()).toBeNull();
    // 旧帧还留在 store 里（latest / last 都是它），但队列已经空了。
    expect(frames.getSnapshot().last?.event).toBe("acquired");

    act(() => root.unmount());
    root = createRoot(host);
    mount();

    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(0);

    push(acquired("b2", 2, [entry("b", "第二批")]));
    expect(titles()).toEqual(["第二批"]);
  });

  it("普通帧与重复批次都不重弹", () => {
    mount();
    push(acquired("b1", 1, [entry("a", "第一批")]));
    confirm();
    expect(modal()).toBeNull();

    push({ event: "console", seq: 2, message: "普通帧" });
    push({ event: "wallet", seq: 3, credits: 100, creditFloor: 0 });
    push({ event: "support", seq: 4, support: [], unclaimed: 0, gearEnabled: true });
    push({ event: "notice", seq: 5, message: "同一提示" });
    expect(modal()).toBeNull();

    // 后端重发同一批（重连 / 回放）：batch 已收过，不再弹第二遍。
    push(acquired("b1", 6, [entry("a", "第一批")]));
    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(0);
  });

  it("frames.reset() 清空队列与去重表，重开后再来的批次照常弹", () => {
    mount();
    push(acquired("b1", 1, [entry("a", "第一批")]));
    push(acquired("b2", 2, [entry("b", "第二批")]));
    expect(titles()).toEqual(["第一批"]);

    act(() => frames.reset());

    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(0);

    push(acquired("b9", 3, [entry("z", "重开后的批次")]));
    expect(titles()).toEqual(["重开后的批次"]);
  });

  it("战斗中（route.running）只排队不渲染，回到星图后才弹出", () => {
    mount();
    push(route(1, true));
    push(acquired("b1", 2, [entry("a", "战利品")]));

    expect(modal()).toBeNull();
    expect(acquisitionQueue.getSnapshot().queue).toHaveLength(1);

    push(route(3, false));

    expect(titles()).toEqual(["战利品"]);
    confirm();
    expect(modal()).toBeNull();
  });

  it("空批次不占一窗，也不挡后面的批次", () => {
    mount();
    push(acquired("empty", 1, []));
    push(acquired("b1", 2, [entry("a", "有东西的批次")]));

    expect(titles()).toEqual(["有东西的批次"]);
  });
});
