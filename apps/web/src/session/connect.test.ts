import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "./http";
import { BACKOFF_START, connectSession } from "./connect";
import { forgetResumableSession, openResumableSession } from "./resume";
import { mockWebLocks } from "./test-locks";

vi.mock("./resume", () => ({ openResumableSession: vi.fn(), forgetResumableSession: vi.fn() }));
const openSession = vi.mocked(openResumableSession);

const pending = () => new Promise<never>(() => undefined);

beforeEach(() => { mockWebLocks(); });

afterEach(() => {
  vi.restoreAllMocks();
  vi.resetAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("会话重连时不会再次恢复已经用过的分存档", async () => {
  vi.useFakeTimers();
  const open = openSession
    .mockResolvedValueOnce({ sid: "first", port: 8770 })
    .mockResolvedValueOnce({ sid: "second", port: 8770 });
  const route = { event: "console", seq: 0, message: "新帧" } as const;
  const poll = vi.spyOn(api, "frames")
    .mockResolvedValueOnce({ next: 88, frames: [route] })
    .mockRejectedValueOnce(new ApiError(404, "会话已退出"))
    .mockResolvedValueOnce({ next: 1, frames: [route] })
    .mockImplementation(pending);
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const received = vi.fn();
  const lost = vi.fn();
  const session = connectSession({ run: "run-a", slot: "checkpoint", onFrame: received, onSessionLost: lost });
  await vi.advanceTimersByTimeAsync(0);
  expect(lost).toHaveBeenCalledTimes(1);
  expect(session.sid).toBeNull();
  expect(forgetResumableSession).toHaveBeenCalledWith("run-a", "first");
  expect(received.mock.calls).toEqual([[{ ...route, seq: 88 }]]);
  expect(open).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(BACKOFF_START);
  expect(open.mock.calls).toEqual([["run-a", "checkpoint", undefined], ["run-a", undefined, undefined]]);
  expect(poll.mock.calls.map(([sid, after]) => [sid, after])).toEqual([["first", 0], ["first", 88], ["second", 0], ["second", 1]]);
  expect(received.mock.calls).toEqual([[{ ...route, seq: 88 }], [{ ...route, seq: 1 }]]);
  await session.close();
});

it("明确读档时，打开请求丢回复会保留原读档意图并重试续接", async () => {
  vi.useFakeTimers();
  openSession.mockRejectedValueOnce(new TypeError("Failed to fetch")).mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(pending);
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const onOpenError = vi.fn();
  const session = connectSession({ run: "run-a", slot: "checkpoint", onFrame: vi.fn(), onOpenError });
  await vi.advanceTimersByTimeAsync(0);
  expect(session.status).toBe("retrying");
  expect(onOpenError).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(BACKOFF_START);
  expect(session.status).toBe("live");
  expect(openSession.mock.calls).toEqual([["run-a", "checkpoint", undefined], ["run-a", "checkpoint", undefined]]);
  await session.close();
});

it("关闭旧会话失败时保留连接，允许重试", async () => {
  openSession.mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  vi.spyOn(api, "closeSession").mockRejectedValueOnce(new ApiError(503, "关闭失败")).mockResolvedValueOnce(undefined);
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  await vi.waitFor(() => expect(session.status).toBe("live"));
  await expect(session.close()).rejects.toThrow("关闭失败");
  expect(session.sid).toBe("old");
  await session.close();
  expect(session.sid).toBeNull();
});

it("退出先等手动存档提交，再等待后端完成关闭", async () => {
  openSession.mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  let accepted!: (value: { ok: true }) => void;
  const send = vi.spyOn(api, "actions").mockReturnValue(new Promise((resolve) => { accepted = resolve; }));
  let finished!: () => void;
  const close = vi.spyOn(api, "closeSession").mockReturnValue(new Promise((resolve) => { finished = resolve; }));
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  await vi.waitFor(() => expect(session.status).toBe("live"));
  const save = session.send({ action: "save_slot", name: "分档" });
  const exit = session.close();
  await Promise.resolve();
  expect(send).toHaveBeenCalledWith("old", { action: "save_slot", name: "分档" });
  expect(close).not.toHaveBeenCalled();
  accepted({ ok: true });
  await save;
  await vi.waitFor(() => expect(close).toHaveBeenCalledWith("old"));
  expect(session.sid).toBe("old");
  finished();
  await exit;
  expect(session.sid).toBeNull();
});

it("手动存档拒绝时向调用方报告，且不会重试该动作", async () => {
  openSession.mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  const send = vi.spyOn(api, "actions").mockRejectedValue(new ApiError(503, "动作队列已满"));
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  await vi.waitFor(() => expect(session.status).toBe("live"));
  await expect(session.send({ action: "save_slot", name: "分档" })).rejects.toThrow("动作队列已满");
  await session.close();
  expect(send).toHaveBeenCalledTimes(1);
});

it("关闭报错后不会因旧会话消失而自动重开", async () => {
  let missing!: (reason: Error) => void;
  const open = openSession.mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockReturnValue(new Promise((_, reject) => { missing = reject; }));
  vi.spyOn(api, "closeSession").mockRejectedValue(new ApiError(503, "存档失败"));
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  await vi.waitFor(() => expect(session.status).toBe("live"));
  await expect(session.close()).rejects.toThrow("存档失败");
  missing(new ApiError(404, "会话不存在"));
  await vi.waitFor(() => expect(session.status).toBe("ended"));
  expect(open).toHaveBeenCalledTimes(1);
});

it("普通动作和手动存档依次发送，失败后继续后续提交且不重放", async () => {
  openSession.mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(pending);
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  let fail!: (error: Error) => void;
  const send = vi.spyOn(api, "actions")
    .mockReturnValueOnce(new Promise((_, reject) => { fail = reject; }))
    .mockResolvedValue({ ok: true });
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  const refresh = { action: "refresh" } as const;
  await expect(session.send(refresh)).rejects.toThrow("尚未连接");
  expect(send).not.toHaveBeenCalled();
  await vi.waitFor(() => expect(session.status).toBe("live"));
  const save = { action: "save_slot", name: "分档" } as const;
  const inventory = { action: "inventory" } as const;
  const first = expect(session.send(refresh)).rejects.toThrow("网络中断");
  const second = session.send(save);
  const third = session.send(inventory);
  await Promise.resolve();
  expect(send.mock.calls).toEqual([["old", refresh]]);
  fail(new Error("网络中断"));
  await Promise.all([first, second, third]);
  await session.close();
  expect(send.mock.calls).toEqual([["old", refresh], ["old", save], ["old", inventory]]);
});

it("旧 sid 作废后，待发送的动作不会发给新会话", async () => {
  vi.useFakeTimers();
  openSession.mockResolvedValueOnce({ sid: "old", port: 8770 }).mockResolvedValueOnce({ sid: "new", port: 8770 });
  let missing!: (error: Error) => void;
  vi.spyOn(api, "frames")
    .mockReturnValueOnce(new Promise((_, reject) => { missing = reject; }))
    .mockImplementation(pending);
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  let accept!: (result: { ok: true }) => void;
  const send = vi.spyOn(api, "actions")
    .mockReturnValueOnce(new Promise((resolve) => { accept = resolve; }))
    .mockResolvedValue({ ok: true });
  const session = connectSession({ run: "run-a", onFrame: vi.fn() });
  await vi.waitFor(() => expect(session.status).toBe("live"));
  const first = session.send({ action: "refresh" });
  const queued = expect(session.send({ action: "shop" })).rejects.toThrow("原旅程会话已结束");
  await Promise.resolve();
  missing(new ApiError(404, "会话不存在"));
  await vi.advanceTimersByTimeAsync(0);
  await vi.advanceTimersByTimeAsync(BACKOFF_START);
  const newAction = { action: "inventory" } as const;
  await session.send(newAction);
  accept({ ok: true });
  await Promise.all([first, queued]);
  expect(send.mock.calls).toEqual([["old", { action: "refresh" }], ["new", newAction]]);
  await session.close();
});

it("进程退出时忘记续接项并停止轮询", async () => {
  openSession.mockResolvedValue({ sid: "old", port: 8770 });
  const poll = vi.spyOn(api, "frames").mockResolvedValueOnce({ next: 1, frames: [{ event: "closed", code: 0, seq: 0 }] });
  const onFrame = vi.fn();
  const session = connectSession({ run: "run-a", onFrame });
  await vi.waitFor(() => expect(session.status).toBe("ended"));
  expect(onFrame).toHaveBeenCalledWith({ event: "closed", code: 0, seq: 1 });
  expect(forgetResumableSession).toHaveBeenCalledExactlyOnceWith("run-a", "old");
  expect(poll).toHaveBeenCalledTimes(1);
});

it("会话被新窗口接管后停止轮询：不显示错误提示，也不关闭新窗口的会话", async () => {
  openSession.mockResolvedValue({ sid: "shared", port: 8770 });
  const poll = vi.spyOn(api, "frames").mockRejectedValue(new ApiError(409, "会话已由新的窗口接管。", "SESSION_SUPERSEDED"));
  const close = vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const onStatus = vi.fn();
  const session = connectSession({ run: "run-a", onFrame: vi.fn(), onStatus });
  await vi.waitFor(() => expect(session.status).toBe("ended"));
  expect(onStatus).toHaveBeenLastCalledWith("ended", undefined);
  expect(forgetResumableSession).toHaveBeenCalledWith("run-a", "shared");
  expect(poll).toHaveBeenCalledTimes(1);
  await session.close();
  expect(close).not.toHaveBeenCalled();
});

it("会话请求携带当前窗口的续接键；页面离开时仅保留续接票据，不关闭会话", async () => {
  const key = "c".repeat(32);
  openSession.mockResolvedValue({ sid: "shared", port: 8770, key });
  const poll = vi.spyOn(api, "frames").mockImplementation(pending);
  const action = vi.spyOn(api, "actions").mockResolvedValue({ ok: true });
  const close = vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const onStatus = vi.fn();
  const owner = connectSession({ run: "run-a", onFrame: vi.fn(), onStatus });
  await vi.waitFor(() => expect(owner.status).toBe("live"));
  expect(poll.mock.calls[0][4]).toBe(key);
  await owner.send({ action: "refresh" });
  expect(action).toHaveBeenCalledExactlyOnceWith("shared", { action: "refresh" }, key);

  window.dispatchEvent(new PageTransitionEvent("pagehide"));
  expect(owner.status).toBe("ended");
  expect(poll.mock.calls[0][3]?.aborted).toBe(true);
  expect(forgetResumableSession).not.toHaveBeenCalled();
  await owner.close();
  expect(close).not.toHaveBeenCalled();
  expect(onStatus).toHaveBeenCalled();
});

it("显示后端给出的关闭失败原因", async () => {
  const fetch = vi.fn().mockResolvedValueOnce(Response.json({ error: "会话未在 120 秒内正常退出。" }, { status: 504 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.closeSession("old")).rejects.toMatchObject({ status: 504, message: "会话未在 120 秒内正常退出。" });
  expect(fetch).toHaveBeenCalledWith("/api/sessions/old", { method: "DELETE" });
});
