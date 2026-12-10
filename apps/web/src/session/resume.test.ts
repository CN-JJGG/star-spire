import { afterEach, beforeEach, expect, it, vi } from "vitest";

beforeEach(() => {
  vi.resetModules();
  sessionStorage.clear();
});

afterEach(() => vi.restoreAllMocks());

async function setup() {
  const { api, ApiError } = await import("./http");
  return { ...await import("./resume"), open: vi.spyOn(api, "openSession"), ApiError };
}

it("首包可能没送达，也可能只丢了回复，刷新后用原键和槽位续接", async () => {
  const { open, openResumableSession } = await setup();
  open.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  await expect(openResumableSession("run-a", "checkpoint")).rejects.toThrow("Failed to fetch");
  const key = open.mock.calls[0][1];
  expect(key).toMatch(/^[a-f0-9]{32}$/);
  expect(open).toHaveBeenCalledExactlyOnceWith({ run: "run-a", slot: "checkpoint" }, key);

  vi.resetModules();
  const refreshed = await setup();
  refreshed.open.mockResolvedValue({ sid: "first", port: 8770 });
  await expect(refreshed.openResumableSession("run-a")).resolves.toMatchObject({ sid: "first" });
  expect(refreshed.open).toHaveBeenCalledExactlyOnceWith({ run: "run-a", slot: "checkpoint" }, key);
});

it("已确认的槽位刷新时只传恢复键，明确关闭后读同一槽位会创建新键", async () => {
  const { open, openResumableSession } = await setup();
  open.mockResolvedValue({ sid: "first", port: 8770 });
  await openResumableSession("run-a", "checkpoint");
  const key = open.mock.calls[0][1];

  vi.resetModules();
  const refreshed = await setup();
  refreshed.open.mockResolvedValue({ sid: "first", port: 8770 });
  refreshed.forgetResumableSession("run-a", "unrelated");
  await refreshed.openResumableSession("run-a");
  expect(refreshed.open).toHaveBeenCalledExactlyOnceWith({ run: "run-a" }, key);

  refreshed.forgetResumableSession("run-a", "first");
  refreshed.open.mockResolvedValue({ sid: "second", port: 8770 });
  await refreshed.openResumableSession("run-a", "checkpoint");
  const newKey = refreshed.open.mock.calls[1][1];
  expect(newKey).toMatch(/^[a-f0-9]{32}$/);
  expect(newKey).not.toBe(key);
  expect(refreshed.open).toHaveBeenNthCalledWith(2, { run: "run-a", slot: "checkpoint" }, newKey);
});

it("显式读取已确认票据的同一分档，旧会话失效也把槽位交给新会话", async () => {
  const { open, openResumableSession } = await setup();
  open.mockResolvedValue({ sid: "old", port: 8770 });
  await openResumableSession("run-a", "checkpoint");
  const key = open.mock.calls[0][1];

  vi.resetModules();
  const next = await setup();
  next.open.mockResolvedValue({ sid: "new", port: 8770 });
  await expect(next.openResumableSession("run-a", "checkpoint")).resolves.toMatchObject({ sid: "new" });
  expect(next.open).toHaveBeenCalledExactlyOnceWith({ run: "run-a", slot: "checkpoint" }, key);
});

it("并行续接共用一次打开请求，冲突槽位会明确失败", async () => {
  const { open, openResumableSession } = await setup();
  open.mockResolvedValue({ sid: "first", port: 8770 });
  const first = openResumableSession("run-a", "checkpoint");
  expect(openResumableSession("run-a")).toBe(first);
  await expect(openResumableSession("run-a", "other")).rejects.toMatchObject({ status: 409 });
  await first;
  expect(open).toHaveBeenCalledTimes(1);
});

it("后端明确拒绝打开时清理未确认的读档意图", async () => {
  const { open, openResumableSession, ApiError } = await setup();
  open.mockRejectedValueOnce(new ApiError(404, "分档不存在")).mockResolvedValue({ sid: "first", port: 8770 });
  await expect(openResumableSession("run-a", "checkpoint")).rejects.toMatchObject({ status: 404 });
  await openResumableSession("run-a");
  expect(open.mock.calls[1][1]).not.toBe(open.mock.calls[0][1]);
  expect(open).toHaveBeenNthCalledWith(2, { run: "run-a" }, expect.any(String));
});
