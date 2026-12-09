import { afterEach, expect, it, vi } from "vitest";
import { api, ApiError } from "./http";
import { BACKOFF_START, connectSession } from "./connect";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("会话重连时不会再次恢复已经用过的分存档", async () => {
  vi.useFakeTimers();
  const open = vi.spyOn(api, "openSession")
    .mockResolvedValueOnce({ sid: "first", port: 8770 })
    .mockResolvedValueOnce({ sid: "second", port: 8770 });
  vi.spyOn(api, "frames")
    .mockRejectedValueOnce(new ApiError(404, "会话已退出"))
    .mockImplementation(() => new Promise(() => undefined));
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const session = await connectSession({ run: "run-a", slot: "checkpoint", onFrame: vi.fn() });
  await vi.advanceTimersByTimeAsync(BACKOFF_START);
  expect(open.mock.calls).toEqual([[{ run: "run-a", slot: "checkpoint" }], [{ run: "run-a" }]]);
  await session.close();
});

it("关闭旧会话失败时保留连接，允许重试", async () => {
  vi.spyOn(api, "openSession").mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  vi.spyOn(api, "closeSession").mockRejectedValueOnce(new ApiError(503, "关闭失败")).mockResolvedValueOnce(undefined);
  const session = await connectSession({ run: "run-a", onFrame: vi.fn() });
  await expect(session.close()).rejects.toThrow("关闭失败");
  expect(session.sid).toBe("old");
  await session.close();
  expect(session.sid).toBeNull();
});

it("退出先等手动存档提交，再等待后端完成关闭", async () => {
  vi.spyOn(api, "openSession").mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  let accepted!: (value: { ok: true }) => void;
  const send = vi.spyOn(api, "actions").mockReturnValue(new Promise((resolve) => { accepted = resolve; }));
  let finished!: () => void;
  const close = vi.spyOn(api, "closeSession").mockReturnValue(new Promise((resolve) => { finished = resolve; }));
  const session = await connectSession({ run: "run-a", onFrame: vi.fn() });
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
  vi.spyOn(api, "openSession").mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockImplementation(() => new Promise(() => undefined));
  const send = vi.spyOn(api, "actions").mockRejectedValue(new ApiError(503, "动作队列已满"));
  vi.spyOn(api, "closeSession").mockResolvedValue(undefined);
  const session = await connectSession({ run: "run-a", onFrame: vi.fn() });
  await expect(session.send({ action: "save_slot", name: "分档" })).rejects.toThrow("动作队列已满");
  await session.close();
  expect(send).toHaveBeenCalledTimes(1);
});

it("关闭报错后不会因旧会话消失而自动重开", async () => {
  let missing!: (reason: Error) => void;
  const open = vi.spyOn(api, "openSession").mockResolvedValue({ sid: "old", port: 8770 });
  vi.spyOn(api, "frames").mockReturnValue(new Promise((_, reject) => { missing = reject; }));
  vi.spyOn(api, "closeSession").mockRejectedValue(new ApiError(503, "存档失败"));
  const session = await connectSession({ run: "run-a", onFrame: vi.fn() });
  await expect(session.close()).rejects.toThrow("存档失败");
  missing(new ApiError(404, "会话不存在"));
  await vi.waitFor(() => expect(session.status).toBe("ended"));
  expect(open).toHaveBeenCalledTimes(1);
});

it("显示后端给出的关闭失败原因", async () => {
  const fetch = vi.fn().mockResolvedValueOnce(Response.json({ error: "会话未在 120 秒内正常退出。" }, { status: 504 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.closeSession("old")).rejects.toMatchObject({ status: 504, message: "会话未在 120 秒内正常退出。" });
  expect(fetch).toHaveBeenCalledWith("/api/sessions/old", { method: "DELETE" });
});
