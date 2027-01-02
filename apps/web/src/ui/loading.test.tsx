// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { Frame } from "../protocol/frames";
import { frames } from "../session/store";
import { LoadingProgress } from "./loading";

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.useFakeTimers();
  frames.reset();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("没有进度帧时显示不确定进度条与兜底文案", () => {
  act(() => root.render(<LoadingProgress fallback="正在连接本局群岛服务器…" />));
  expect(host.textContent).toContain("正在连接本局群岛服务器");
  const bar = host.querySelector('[role="progressbar"]');
  expect(bar?.hasAttribute("data-indeterminate")).toBe(true);
  expect(bar?.getAttribute("aria-valuenow")).toBeNull();
});

it("loading 帧显示阶段、百分比、细节和累计等待时间", async () => {
  act(() => root.render(<LoadingProgress />));
  act(() => {
    frames.push({
      event: "loading", seq: 1, stage: "正在读取旅程存档", percent: 52, elapsed: 3, detail: "服务输出 2 行",
    } as Frame);
  });
  expect(host.textContent).toContain("正在读取旅程存档");
  expect(host.textContent).toContain("52%");
  expect(host.textContent).toContain("服务输出 2 行");
  expect(host.textContent).toContain("已等待 3 秒");
  const bar = host.querySelector('[role="progressbar"]');
  expect(bar?.getAttribute("aria-valuenow")).toBe("52");
  expect((host.querySelector(".ss-loading__fill") as HTMLElement).style.width).toBe("52%");

  await act(async () => {
    await vi.advanceTimersByTimeAsync(2000);
  });
  expect(host.textContent).toContain("已等待 5 秒");
});

it("进度帧重置后回到不确定状态", () => {
  act(() => root.render(<LoadingProgress fallback="正在进入群岛…" />));
  act(() => {
    frames.push({ event: "loading", seq: 1, stage: "正在启动群岛服务", percent: 12 } as Frame);
  });
  expect(host.textContent).toContain("12%");
  act(() => frames.reset());
  expect(host.textContent).toContain("正在进入群岛");
  expect(host.querySelector('[role="progressbar"]')?.hasAttribute("data-indeterminate")).toBe(true);
});
