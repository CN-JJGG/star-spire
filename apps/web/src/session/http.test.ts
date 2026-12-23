import { afterEach, expect, it, vi } from "vitest";
import { api, ApiError } from "./http";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("续接键只放在打开会话的请求头，首包可同时指定分档", async () => {
  const opened = { sid: "first", port: 8770 };
  const fetch = vi.fn().mockResolvedValueOnce(Response.json(opened)).mockResolvedValueOnce(Response.json(opened));
  vi.stubGlobal("fetch", fetch);
  const key = "a".repeat(32);
  const body = { run: "run-a", slot: "checkpoint" };
  await expect(api.openSession(body, key)).resolves.toEqual(opened);
  expect(fetch).toHaveBeenNthCalledWith(1, "/api/sessions", {
    method: "POST",
    headers: { "content-type": "application/json", "X-Session-Resume-Key": key },
    body: JSON.stringify(body),
  });
  await expect(api.openSession({ run: "run-b" })).resolves.toEqual(opened);
  expect(fetch).toHaveBeenNthCalledWith(2, "/api/sessions", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ run: "run-b" }),
  });
});

it("重命名只提交 name 一个键，并回该旅程的一行", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ id: "run-a", name: "新名称" }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.renameJourney("run-a", "新名称")).resolves.toMatchObject({ name: "新名称" });
  expect(fetch).toHaveBeenCalledWith("/api/journeys/run-a", {
    method: "PATCH",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name: "新名称" }),
  });
});

it("查询后端已打开的存档；会话帧与动作请求携带续接键请求头", async () => {
  const key = "b".repeat(32);
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ run: "run-a", slot: null }))
    .mockResolvedValueOnce(Response.json({ next: 0, frames: [] }))
    .mockResolvedValueOnce(Response.json({ ok: true }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.activeSession()).resolves.toEqual({ run: "run-a", slot: null });
  expect(fetch).toHaveBeenNthCalledWith(1, "/api/sessions/active", { signal: undefined });
  await api.frames("sid-1", 3, 1000, undefined, key);
  expect(fetch).toHaveBeenNthCalledWith(2, "/api/sessions/sid-1/frames?after=3&timeout=1000", {
    signal: undefined,
    headers: { "X-Session-Resume-Key": key },
  });
  await api.actions("sid-1", { action: "refresh" }, key);
  expect(fetch).toHaveBeenNthCalledWith(3, "/api/sessions/sid-1/actions", {
    method: "POST",
    headers: { "content-type": "application/json", "X-Session-Resume-Key": key },
    signal: undefined,
    body: JSON.stringify({ action: "refresh" }),
  });
  expect(new ApiError(409, "x", "SESSION_SUPERSEDED")).toMatchObject({ status: 409, code: "SESSION_SUPERSEDED" });
});

it("删除不解析 204 的空响应体，失败时给出后端的人话", async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ error: "旅程正在运行，请先关闭会话。", code: "SAVE_BUSY" }, { status: 409 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.deleteJourney("run-a")).resolves.toBeUndefined();
  await expect(api.deleteJourney("run-a")).rejects.toMatchObject({ status: 409, message: "旅程正在运行，请先关闭会话。" });
});

it("配置写入沿用结构化错误，成功时不读取响应体", async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(Response.json({ error: "写入失败", hint: "检查运行目录" }, { status: 503 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.saveConfig("slay_display", {})).resolves.toBeUndefined();
  await expect(api.saveConfig("slay_display", {})).rejects.toMatchObject({
    status: 503, message: "写入失败\n检查运行目录",
  });
});

it.each(["server error", "{", "null", '{"error":42}'])("错误正文 %s 无结构化消息时保留原文", async (body) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status: 500 })));
  await expect(api.health()).rejects.toMatchObject({ status: 500, message: body });
});

it("错误正文为空时使用状态文本，读取取消则继续传播", async () => {
  const aborted = new Response(null, { status: 500 });
  const reason = new DOMException("Aborted", "AbortError");
  vi.spyOn(aborted, "text").mockRejectedValue(reason);
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(new Response(null, { status: 500, statusText: "Server error" }))
    .mockResolvedValueOnce(aborted));
  await expect(api.health()).rejects.toMatchObject({ status: 500, message: "Server error" });
  await expect(api.health()).rejects.toBe(reason);
});

it("关闭不存在的会话仍然成功", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 404 })));
  await expect(api.closeSession("old")).resolves.toBeUndefined();
});

it("导入按 application/zip 原样上传 zip 字节", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ id: "run-b", name: "导入的旅程" }, { status: 201 }));
  vi.stubGlobal("fetch", fetch);
  const zip = new Blob([new Uint8Array([80, 75, 3, 4])], { type: "application/zip" });
  await expect(api.importJourney(zip)).resolves.toMatchObject({ id: "run-b" });
  expect(fetch).toHaveBeenCalledWith("/api/journeys/import", {
    method: "POST",
    headers: { "content-type": "application/zip" },
    body: zip,
  });
});

it("导出成功时以 <id>.zip 触发浏览器下载", async () => {
  const downloads: string[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    downloads.push(this.download);
  });
  const create = URL.createObjectURL;
  const revoke = URL.revokeObjectURL;
  URL.createObjectURL = () => "blob:export";
  URL.revokeObjectURL = () => undefined;
  const fetch = vi.fn().mockResolvedValue(
    new Response(new Uint8Array([80, 75, 3, 4]), { status: 200, headers: { "content-type": "application/zip" } }),
  );
  vi.stubGlobal("fetch", fetch);
  try {
    await api.exportJourney("run-a");
    expect(fetch).toHaveBeenCalledWith("/api/journeys/run-a/export");
    expect(downloads).toEqual(["run-a.zip"]);
  } finally {
    URL.createObjectURL = create;
    URL.revokeObjectURL = revoke;
  }
});

it("导出失败时抛 ApiError，不触发下载", async () => {
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  const fetch = vi.fn().mockResolvedValue(Response.json({ error: "旅程正在运行，请先关闭会话。" }, { status: 409 }));
  vi.stubGlobal("fetch", fetch);
  await expect(api.exportJourney("run-a")).rejects.toBeInstanceOf(ApiError);
  expect(click).not.toHaveBeenCalled();
});
