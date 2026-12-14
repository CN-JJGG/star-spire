// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { EventDetailFrame, Frame } from "../protocol/frames";
import { frames } from "../session/store";
import { overlay } from "../ui";
import { DetailBridge } from "./DetailBridge";

const send = vi.hoisted(() => vi.fn(() => Promise.resolve()));
vi.mock("../session/client", () => ({ useSession: () => ({ send, status: "live" }) }));

beforeAll(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

let host: HTMLDivElement;
let root: Root;
let push: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  frames.reset();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  push = vi.spyOn(overlay, "push");
});

afterEach(() => {
  act(() => root.unmount());
  push.mockRestore();
  document.body.innerHTML = "";
});

const detail = (seq: number, source = ""): EventDetailFrame => ({
  event: "event_detail",
  seq,
  key: "item:relic::snake_bite",
  source,
  title: "蛇咬!?",
  description: "攻击速度提高。",
  quality: 7,
  icon: null,
  related: [],
});

describe("DetailBridge", () => {
  it("只消费刚到的手动详情帧；悬停不弹，重挂载不重放历史详情", () => {
    act(() => root.render(<DetailBridge />));
    act(() => frames.push(detail(1) as Frame));
    expect(push).toHaveBeenCalledTimes(1);
    expect(push.mock.calls[0][0]).toMatchObject({ title: "蛇咬!?", payload: "event-detail:1" });

    // 屏幕/bridge 重挂载时，store.latest 仍留着旧帧，但它不能被补弹。
    act(() => root.unmount());
    root = createRoot(host);
    act(() => root.render(<DetailBridge />));
    expect(push).toHaveBeenCalledTimes(1);

    act(() => frames.push(detail(2, "hover") as Frame));
    expect(push).toHaveBeenCalledTimes(1);

    // 之后真正的手动详情仍可开窗。
    act(() => frames.push(detail(3) as Frame));
    expect(push).toHaveBeenCalledTimes(2);
    expect(push.mock.calls[1][0]).toMatchObject({ title: "蛇咬!?", payload: "event-detail:3" });
  });
});
