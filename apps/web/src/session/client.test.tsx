import { createElement, act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SessionProvider } from "./client";
import { frames } from "./store";

/**
 * SessionProvider 的底线：没有 run 就没有会话。
 * 修之前 /home、/saves、/settings 会白开一个后端进程（POST /api/sessions），
 * 这条测试盯着那次请求不许再出现。不引 @testing-library —— 一个 createRoot 够用。
 */
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("SessionProvider", () => {
  const fetchSpy = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchSpy);
    fetchSpy.mockResolvedValue({ ok: true, json: async () => ({ ok: true }) });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    fetchSpy.mockReset();
    frames.reset();
    document.body.innerHTML = "";
  });

  it("run 为空时不发任何请求，帧表保持空闲", async () => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(createElement(SessionProvider as never, { run: "" }, createElement("div")));
    });
    await new Promise((r) => setTimeout(r, 20));
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(frames.getSnapshot().connected).toBe(false);
    await act(async () => root.unmount());
  });
});
