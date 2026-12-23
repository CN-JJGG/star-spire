import type { Action } from "../protocol/actions";
import type { Frame } from "../protocol/frames";
import type { CustomPreset, DifficultyDraft, DifficultyImport, DifficultyMode } from "../protocol/difficulties";

/**
 * PORT-CONTRACT §2 的 HTTP 表。非成功 HTTP 响应抛 ApiError（带 status）；
 * 请求取消、网络故障和成功响应的解析错误照常传播。
 */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** 后端返回的结构化错误码（如 SESSION_SUPERSEDED、SAVE_BUSY）；未返回时为 undefined。 */
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function ensureOk(res: Response): Promise<void> {
  if (res.ok) return;

  let text = "";
  let payload: unknown;
  try {
    text = await res.text();
    if (text) payload = JSON.parse(text);
  } catch (err) {
    // Plain text or an unreadable body can still be reported as an HTTP error.
    if (!(err instanceof SyntaxError || err instanceof TypeError)) throw err;
  }

  if (typeof payload === "object" && payload !== null &&
      "error" in payload && typeof payload.error === "string" && payload.error) {
    const hint = "hint" in payload && typeof payload.hint === "string" ? payload.hint : "";
    const code = "code" in payload && typeof payload.code === "string" ? payload.code : undefined;
    throw new ApiError(res.status, hint ? `${payload.error}\n${hint}` : payload.error, code);
  }
  throw new ApiError(res.status, text || res.statusText);
}

async function json<T>(res: Response): Promise<T> {
  await ensureOk(res);
  return (await res.json()) as T;
}

const post = <T>(url: string, body: unknown, options?: Pick<RequestInit, "headers" | "signal">) =>
  fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", ...(options?.headers as Record<string, string> | undefined) },
    signal: options?.signal,
    body: JSON.stringify(body),
  }).then((r) => json<T>(r));

const patch = <T>(url: string, body: unknown) =>
  fetch(url, {
    method: "PATCH",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  }).then((r) => json<T>(r));

const get = <T>(url: string, signal?: AbortSignal) => fetch(url, { signal }).then((r) => json<T>(r));

function downloadFile(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  // 立刻 revoke 会让部分浏览器来不及接手这次下载
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

const difficultyQuery = (mode: DifficultyMode, name: string) => new URLSearchParams({ mode, name });

export interface JourneySummary {
  id: string;
  name: string;
  mode: string;
  player: string;
  avatar?: string | null;
  seed: number | null;
  lastPlayed: string;
  created: string;
  commander: string;
}

export interface SessionOpen {
  sid: string;
  port: number;
}

export interface FramesResponse {
  next: number;
  frames: Frame[];
}

export interface InstallInfo {
  ok: boolean;
  path: string;
  version: string;
  branch: string;
  [key: string]: unknown;
}

export const api = {
  health: (signal?: AbortSignal) => get<{ ok: boolean; version: string }>("/api/health", signal),

  openSession: (body: { run: string; slot?: string; fixtures?: boolean }, key?: string) =>
    post<SessionOpen>("/api/sessions", body, key === undefined ? undefined : { headers: { "X-Session-Resume-Key": key } }),

  /** 后端当前已打开的存档；新前端启动时据此直接进入存档页面，无则为 null。 */
  activeSession: (signal?: AbortSignal) =>
    get<{ run: string | null; slot?: string | null }>("/api/sessions/active", signal),

  /** 长轮询：timeout 由后端限制到 25000（PORT-CONTRACT §2）；携带续接键以识别被接管的旧窗口。 */
  frames: (sid: string, after: number, timeout = 20000, signal?: AbortSignal, key?: string) =>
    fetch(
      `/api/sessions/${encodeURIComponent(sid)}/frames?after=${after}&timeout=${timeout}`,
      key === undefined ? { signal } : { signal, headers: { "X-Session-Resume-Key": key } },
    ).then((r) => json<FramesResponse>(r)),

  actions: (sid: string, action: Action, key?: string) =>
    post<{ ok: true }>(
      `/api/sessions/${encodeURIComponent(sid)}/actions`,
      action,
      key === undefined ? undefined : { headers: { "X-Session-Resume-Key": key } },
    ),

  closeSession: (sid: string, key?: string) =>
    fetch(`/api/sessions/${encodeURIComponent(sid)}`, {
      method: "DELETE",
      ...(key === undefined ? {} : { headers: { "X-Session-Resume-Key": key } }),
    })
      .then((res) => res.status === 404 ? undefined : ensureOk(res)),

  journeys: (signal?: AbortSignal) => get<{ items: JourneySummary[] }>("/api/journeys", signal),

  createJourney: (request: unknown) => post<{ id: string }>("/api/journeys", request),

  /** 指挥官解锁进度：clears = 各主线指挥官通关一周目的次数，unlocked = 已解锁的主线指挥官。 */
  unlockMain: (code: string) => post<{ unlocked: string[] }>("/api/progression/unlock", { code }),
  progression: (signal?: AbortSignal) =>
    get<{ clears: Record<string, number>; cleared: string[]; unlocked: string[] }>("/api/progression", signal),

  /** 重命名：后端要求 body 只有 name 一个键（app.py 的 rename_journey），回的是该旅程的一行。 */
  renameJourney: (id: string, name: string) =>
    patch<JourneySummary>(`/api/journeys/${encodeURIComponent(id)}`, { name }),

  /** 删除：成功是 204 无响应体；失败照常抛 ApiError。 */
  deleteJourney: (id: string) =>
    fetch(`/api/journeys/${encodeURIComponent(id)}`, { method: "DELETE" }).then(ensureOk),

  /** 导入：zip 字节原样上传，Content-Type 必须是 application/zip，回的是导入进来的那一行。 */
  importJourney: (zip: Blob | File) =>
    fetch("/api/journeys/import", {
      method: "POST",
      headers: { "content-type": "application/zip" },
      body: zip,
    }).then((r) => json<JourneySummary>(r)),

  /** 导出：后端流式回 zip，这里收成 Blob 再触发浏览器下载；失败抛 ApiError。 */
  exportJourney: async (id: string) => {
    const res = await fetch(`/api/journeys/${encodeURIComponent(id)}/export`);
    await ensureOk(res);
    downloadFile(await res.blob(), `${id}.zip`);
  },

  resolveDifficulty: async (mode: DifficultyMode, index: number, data?: CustomPreset["Data"], signal?: AbortSignal) => {
    const result = await post<DifficultyDraft>("/api/difficulties/resolve", { Mode: mode, Index: index, Data: data }, { signal });
    const object = (value: unknown) => !!value && typeof value === "object" && !Array.isArray(value);
    if (!object(result?.data) || !object(result?.values) || typeof result.values.difficulty !== "string") {
      throw new Error("难度预览返回的数据不完整。请重新打开菜单重试。");
    }
    return result;
  },

  saveDifficulty: (preset: CustomPreset) =>
    fetch("/api/difficulties/preset", {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(preset),
    }).then((r) => json<DifficultyImport>(r)),

  deleteDifficulty: (mode: DifficultyMode, name: string) =>
    fetch(`/api/difficulties/preset?${difficultyQuery(mode, name)}`, { method: "DELETE" })
      .then((r) => json<{ items: CustomPreset[] }>(r)),

  importDifficulty: (file: File, mode: DifficultyMode, overwrite = false) =>
    fetch(`/api/difficulties/import?${new URLSearchParams({ mode, overwrite: String(overwrite) })}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: file,
    }).then((r) => json<DifficultyImport>(r)),

  exportDifficulty: async (mode: DifficultyMode, name: string) => {
    const res = await fetch(`/api/difficulties/export?${difficultyQuery(mode, name)}`);
    await ensureOk(res);
    downloadFile(await res.blob(), "star-spire-difficulties.json");
  },

  slots: (id: string, signal?: AbortSignal) =>
    get<{ items: { id: string; name: string; [k: string]: unknown }[] }>(
      `/api/journeys/${encodeURIComponent(id)}/slots`,
      signal,
    ),

  config: (file: string, signal?: AbortSignal) => get<Record<string, unknown>>(`/api/config/${file}`, signal),

  abathurLab: (signal?: AbortSignal) => get<import("../ui/assembly").LabState>("/api/experiments/abathur", signal),
  saveAbathur: (data: import("../ui/assembly").Plan | { code: string }) =>
    post<import("../ui/assembly").LabState>("/api/experiments/abathur", data),

  dehakaLab: (signal?: AbortSignal) => get<{ unlocked: boolean }>("/api/experiments/dehaka", signal),
  stukovLab: (signal?: AbortSignal) => get<{ unlocked: boolean }>("/api/experiments/stukov", signal),
  unlockDehakaLab: (code: string) => post<{ unlocked: boolean }>("/api/experiments/dehaka", { code }),
  unlockStukovLab: (code: string) => post<{ unlocked: boolean }>("/api/experiments/stukov", { code }),

  saveConfig: (file: string, value: Record<string, unknown>) =>
    fetch(`/api/config/${file}`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(value),
    }).then(ensureOk),

  install: (signal?: AbortSignal) => get<InstallInfo>("/api/install", signal),
};
