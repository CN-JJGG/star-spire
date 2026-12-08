import { afterEach, expect, it, vi } from "vitest";
import { api, ApiError } from "./http";
import { BACKOFF_START, connectSession } from "./connect";

afterEach(() => {
  vi.restoreAllMocks();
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
