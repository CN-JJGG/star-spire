// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Frame } from "../protocol/frames";
import { frames } from "../session/store";
import { curtain, CurtainHost } from "./curtain";

let host: HTMLDivElement;
let root: Root;

function Away() {
  const navigate = useNavigate();
  return <button onClick={() => navigate("/home")}>离开</button>;
}

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.useFakeTimers();
  frames.reset();
  curtain.reveal();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  act(() =>
    root.render(
      <MemoryRouter initialEntries={["/session/demo/route"]}>
        <CurtainHost />
        <Away />
      </MemoryRouter>,
    ),
  );
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const route = (seq: number) => ({ event: "route", seq }) as unknown as Frame;

it("盖上后等新一帧星图与预加载时间才放行", async () => {
  act(() => frames.push(route(1)));
  let covered = false;
  void curtain.cover().then(() => {
    covered = true;
  });
  expect(curtain.getSnapshot().on).toBe(true);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(250);
  });
  expect(covered).toBe(true);
  // 盖上之前的那一帧不算
  expect(curtain.getSnapshot().on).toBe(true);
  act(() => frames.push(route(2)));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(249);
  });
  expect(curtain.getSnapshot().on).toBe(true);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(curtain.getSnapshot().on).toBe(false);
});

it("迟迟没有首帧时自己放行，离开局内时立刻放行", async () => {
  void curtain.cover();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(7999);
  });
  expect(curtain.getSnapshot().on).toBe(true);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1);
  });
  expect(curtain.getSnapshot().on).toBe(false);

  void curtain.cover();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(250);
  });
  act(() => host.querySelector("button")!.click());
  expect(curtain.getSnapshot().on).toBe(false);
});
