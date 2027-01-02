import { StrictMode, act, type ReactNode } from "react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import briefingFixture from "../fixtures/json/briefing.json";
import type { BriefingFrame } from "../protocol/frames";
import { Briefing } from "../screens/story/Briefing";
import { FrameRouter } from "../shell/FrameRouter";
import { showNotice } from "../ui/notify";
import { SessionProvider, useSession, type SessionApi } from "./client";
import { BACKOFF_START } from "./connect";
import { api, ApiError } from "./http";
import { openResumableSession } from "./resume";
import { frames } from "./store";
import { mockWebLocks } from "./test-locks";

vi.mock("../ui/notify", () => ({ showNotice: vi.fn() }));
vi.mock("./resume", () => ({ openResumableSession: vi.fn(), forgetResumableSession: vi.fn() }));

const pending = () => new Promise<never>(() => undefined);
const briefingFrame: BriefingFrame = {
  ...briefingFixture,
  event: "briefing",
  seq: 1,
  canSkip: true,
};

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

describe("SessionProvider", () => {
  let host: HTMLDivElement;
  let root: Root;
  let session: SessionApi;

  function Probe({ children }: { children?: ReactNode }) {
    session = useSession();
    return children;
  }

  function TestBriefing() {
    const { send } = useSession();
    return <Briefing frame={briefingFrame} commander="raynor" send={send} />;
  }

  const button = (label: string) => [...host.querySelectorAll("button")].find((item) => item.textContent === label)!;

  beforeEach(() => {
    mockWebLocks();
    frames.reset();
    host = document.createElement("div");
    document.body.appendChild(host);
    root = createRoot(host);
    vi.mocked(openResumableSession).mockResolvedValue({ sid: "old", port: 8770 });
    vi.spyOn(api, "frames").mockImplementation(pending);
    vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  });

  afterEach(async () => {
    await act(async () => root.unmount());
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    vi.resetAllMocks();
    vi.useRealTimers();
    host.remove();
  });

  it("run 为空时不发任何请求，帧表保持空闲", async () => {
    await act(async () => root.render(<SessionProvider run=""><Probe /></SessionProvider>));
    expect(openResumableSession).not.toHaveBeenCalled();
    expect(api.frames).not.toHaveBeenCalled();
    expect(frames.getSnapshot().connected).toBe(false);
    await expect(session.send({ action: "refresh" })).rejects.toThrow("尚未连接");
    expect(showNotice).toHaveBeenCalledWith(expect.stringContaining("尚未连接"), "无法确认动作提交");
  });

  it("会话被新窗口接管时停止连接，不显示错误提示，也不关闭会话", async () => {
    vi.spyOn(api, "frames").mockRejectedValue(new ApiError(409, "会话已由新的窗口接管。", "SESSION_SUPERSEDED"));
    await act(async () => root.render(<SessionProvider run="run-a"><Probe /></SessionProvider>));
    await vi.waitFor(() => expect(session.status).toBe("ended"));
    expect(showNotice).not.toHaveBeenCalled();
    await session.close();
    expect(api.closeSession).not.toHaveBeenCalled();
  });

  it("StrictMode 只打开一次，后台忽略提交结果时仍显示错误", async () => {
    vi.spyOn(api, "actions").mockRejectedValue(new Error("网络中断"));
    await act(async () => root.render(<StrictMode><SessionProvider run="run-a"><Probe /></SessionProvider></StrictMode>));
    expect(openResumableSession).toHaveBeenCalledTimes(1);
    await act(async () => { void session.send({ action: "inventory" }); });
    expect(showNotice).toHaveBeenCalledWith("网络中断", "无法确认动作提交");
    expect(api.actions).toHaveBeenCalledTimes(1);
  });

  it.each([["开始任务", "launch"], ["跳过战斗", "skip_battle"]])("%s失败后恢复按钮并且不重发", async (label, action) => {
    vi.stubGlobal("ResizeObserver", class {
      observe() {}
      unobserve() {}
    });
    vi.spyOn(api, "config").mockResolvedValue({});
    let reject!: (reason: Error) => void;
    const actions = vi.spyOn(api, "actions").mockReturnValue(new Promise((_, fail) => { reject = fail; }));
    await act(async () => root.render(<SessionProvider run="run-a"><TestBriefing /></SessionProvider>));
    await act(async () => {
      button(label).click();
      button(label === "开始任务" ? "跳过战斗" : "开始任务").click();
    });
    expect(actions).toHaveBeenCalledExactlyOnceWith("old", expect.objectContaining({ action }));
    expect(button("开始任务").disabled).toBe(true);
    expect(button("跳过战斗").disabled).toBe(true);
    await act(async () => reject(new ApiError(503, "动作队列已满")));
    expect(showNotice).toHaveBeenCalledExactlyOnceWith("动作队列已满", "无法确认动作提交");
    expect(button("开始任务").disabled).toBe(false);
    expect(button("跳过战斗").disabled).toBe(false);
    expect(actions).toHaveBeenCalledTimes(1);
  });

  it("启动失败时展示后端 error 帧的具体原因，而不是泛化的会话结束提示", async () => {
    const error = { event: "error", seq: 0, message: "读取旅程超时：启动 60 秒内没有任何输出，已关闭本次会话。" } as const;
    vi.spyOn(api, "frames").mockResolvedValueOnce({ next: 2, frames: [error, { event: "closed", code: -1, seq: 0 }] });
    function NavigationProbe() {
      const location = useLocation();
      return <output>{location.pathname}</output>;
    }
    await act(async () => root.render(
      <MemoryRouter initialEntries={["/session/run-a/route"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <SessionProvider run="run-a"><FrameRouter /><NavigationProbe /></SessionProvider>
      </MemoryRouter>,
    ));
    await vi.waitFor(() => expect(showNotice).toHaveBeenCalledWith(error.message, "无法读取旅程"));
    expect(showNotice).not.toHaveBeenCalledWith("旅程会话已结束。", "星际尖塔");
    expect(host.querySelector("output")?.textContent).toBe("/home");
  });

  it("404 立即清除旧帧，新会话的同序号简报接管手动导航", async () => {
    vi.useFakeTimers();
    vi.mocked(openResumableSession).mockResolvedValueOnce({ sid: "old", port: 8770 }).mockResolvedValueOnce({ sid: "new", port: 8770 });
    let rejectOldPoll!: (reason: Error) => void;
    const oldBriefing = { ...briefingFrame, title: "旧简报" };
    const newBriefing = { ...briefingFrame, title: "新简报" };
    const poll = vi.mocked(api.frames)
      .mockResolvedValueOnce({ next: 1, frames: [oldBriefing] })
      .mockReturnValueOnce(new Promise((_, reject) => { rejectOldPoll = reject; }))
      .mockResolvedValueOnce({ next: 1, frames: [newBriefing] });
    function NavigationProbe() {
      const location = useLocation();
      const navigate = useNavigate();
      return <><output>{location.pathname}</output><button onClick={() => navigate("/session/run-a/shop")}>商店</button></>;
    }
    const path = () => host.querySelector("output")?.textContent;
    await act(async () => root.render(
      <MemoryRouter initialEntries={["/session/run-a/route"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <SessionProvider run="run-a"><FrameRouter /><NavigationProbe /></SessionProvider>
      </MemoryRouter>,
    ));
    expect(path()).toBe("/session/run-a/story");
    expect(frames.getSnapshot().latest.briefing).toEqual(oldBriefing);
    await act(async () => button("商店").click());
    expect(path()).toBe("/session/run-a/shop");

    await act(async () => rejectOldPoll(new ApiError(404, "会话不存在")));
    expect(frames.getSnapshot()).toMatchObject({ last: null, latest: {}, count: 0, connected: false });
    expect(path()).toBe("/session/run-a/shop");
    expect(openResumableSession).toHaveBeenCalledTimes(1);

    await act(async () => vi.advanceTimersByTimeAsync(BACKOFF_START));
    expect(poll).toHaveBeenNthCalledWith(3, "new", 0, 20000, expect.any(AbortSignal));
    expect(frames.getSnapshot().latest.briefing).toEqual(newBriefing);
    expect(path()).toBe("/session/run-a/story");
  });
});
