import type { Action } from "../protocol/actions";
import type { Frame } from "../protocol/frames";
import { api, ApiError } from "./http";
import { forgetResumableSession, openResumableSession } from "./resume";

export type ConnectStatus = "idle" | "connecting" | "live" | "retrying" | "ended" | "fixtures";

export interface ConnectOptions {
  run: string;
  slot?: string;
  /** 每帧回调。seq 由这里补上（服务端帧本身不带 seq）。 */
  onFrame: (frame: Frame) => void;
  onStatus?: (status: ConnectStatus, detail?: string) => void;
  onOpenError?: (message: string) => void;
  /** 旧 sid 返回 404，后续帧属于另一个会话。 */
  onSessionLost?: () => void;
  /** 长轮询超时，默认 20000；后端上限 25000。 */
  timeoutMs?: number;
  fixtures?: FixturePlayer;
}

export interface FixturePlayer {
  /** 按顺序吐出帧；返回剩余未吐的帧。 */
  next(lastSeq: number): Promise<Frame[]>;
}

export const BACKOFF_START = 250;
export const BACKOFF_MAX = 4000;

export interface SessionHandle {
  readonly sid: string | null;
  readonly status: ConnectStatus;
  /** 动作按提交顺序发送，失败由调用方处理。 */
  send(action: Action): Promise<void>;
  close(): Promise<void>;
}

const CLOSED_EVENT = "closed";
/** 出图与调试用：地址上有 ?fixtures=1 就让后端回放脚本。 */
const wantsFixtures = () => typeof location !== "undefined" && new URLSearchParams(location.search).has("fixtures");
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const messageOf = (error: unknown) => error instanceof Error ? error.message : String(error);

export function connectSession(opts: ConnectOptions): SessionHandle {
  const timeoutMs = Math.min(opts.timeoutMs ?? 20000, 25000);
  const status = (s: ConnectStatus, detail?: string) => opts.onStatus?.(s, detail);

  if (opts.fixtures) {
    const fixtures = opts.fixtures;
    let seq = 0;
    let stopped = false;
    status("fixtures");
    void (async () => {
      while (!stopped) {
        const batch = await fixtures.next(seq);
        if (!batch.length) {
          await sleep(200);
          continue;
        }
        for (const frame of batch) {
          if (stopped) return;
          seq += 1;
          opts.onFrame({ ...frame, seq });
          if (frame.event === CLOSED_EVENT) {
            stopped = true;
            status("ended");
            return;
          }
        }
      }
    })().catch((error: unknown) => {
      if (stopped) return;
      stopped = true;
      status("ended", messageOf(error));
    });
    return {
      sid: null,
      get status() {
        return stopped ? "ended" : "fixtures";
      },
      send: async () => {
        if (stopped) throw new Error("旅程会话已结束。");
      },
      close: async () => {
        stopped = true;
      },
    };
  }

  let sid: string | null = null;
  let lastSeq = 0;
  let hasOpened = false;
  let opening: ReturnType<typeof openResumableSession> | undefined;
  let closing: Promise<void> | undefined;
  let closeRequested = false;
  let actions = Promise.resolve();
  let current: ConnectStatus = "connecting";
  let disposed = false;
  const polling = new AbortController();
  /** 当前窗口的会话续接键；请求携带此键，会话被接管后旧窗口据此识别并停止轮询。 */
  let ownerKey: string | undefined;

  const setStatus = (s: ConnectStatus, detail?: string) => {
    if (s === current && detail === undefined) return;
    current = s;
    status(s, detail);
  };

  const end = (detail?: string, keepTicket = false) => {
    if (!keepTicket && sid) forgetResumableSession(opts.run, sid);
    sid = null;
    disposed = true;
    polling.abort();
    window.removeEventListener("pagehide", onPageHide);
    setStatus("ended", detail);
  };

  function onPageHide(event: PageTransitionEvent) {
    if (!event.persisted) end(undefined, true);
  }

  const rejectControl = (message: string) => {
    if (disposed) return;
    end(message);
    opts.onOpenError?.(message);
  };

  const loop = async () => {
    let backoff = BACKOFF_START;
    while (!disposed) {
      try {
        if (!sid) {
          setStatus("connecting");
          opening = openResumableSession(opts.run, hasOpened ? undefined : opts.slot, wantsFixtures() || undefined);
          try {
            const opened = await opening;
            if (disposed) return;
            sid = opened.sid;
            ownerKey = opened.key;
            hasOpened = true;
          } finally {
            opening = undefined;
          }
          if (closing) await closing.catch(() => undefined);
          if (disposed) return;
        }
        setStatus("live");
        const res = ownerKey
          ? await api.frames(sid!, lastSeq, timeoutMs, polling.signal, ownerKey)
          : await api.frames(sid!, lastSeq, timeoutMs, polling.signal);
        if (closing) await closing.catch(() => undefined);
        if (disposed) return;
        backoff = BACKOFF_START;
        // next 与实际帧数一起定位缓冲区里的第一帧。后端可能已丢掉最旧的若干帧。
        if (Number.isFinite(res.next)) lastSeq = Math.max(lastSeq, res.next - res.frames.length);
        for (const frame of res.frames) {
          if (frame.event === CLOSED_EVENT) end();
          opts.onFrame({ ...frame, seq: ++lastSeq });
          if (disposed) return;
        }
      } catch (err) {
        if (closing) await closing.catch(() => undefined);
        if (disposed) return;
        // 会话已被新窗口接管：停止轮询并退出，不显示错误提示。
        if (err instanceof ApiError && err.code === "SESSION_SUPERSEDED") {
          end();
          return;
        }
        // 网络错误可能只是丢了打开回复，续接票能安全重试同一次打开。
        if (!hasOpened && opts.onOpenError && err instanceof ApiError) {
          end();
          opts.onOpenError(messageOf(err));
          return;
        }
        if (err instanceof ApiError && err.status === 410) {
          end(err.message);
          return;
        }
        if (err instanceof ApiError && err.status === 404 && sid) {
          if (closeRequested) {
            end();
            return;
          }
          forgetResumableSession(opts.run, sid);
          sid = null;
          lastSeq = 0;
          actions = Promise.resolve();
          opts.onSessionLost?.();
        }
        setStatus("retrying", messageOf(err));
        await sleep(backoff);
        backoff = Math.min(backoff * 2, BACKOFF_MAX);
      }
    }
  };

  status("connecting");
  window.addEventListener("pagehide", onPageHide);
  // 后端已有打开的存档时，新开或刷新的窗口直接接入；会话接管由后端完成，
  // 旧窗口收到 SESSION_SUPERSEDED 后停止轮询。
  void Promise.resolve().then(() => {
    if (disposed || closing) return;
    void loop().catch((error: unknown) => rejectControl(messageOf(error)));
  });

  return {
    get sid() {
      return sid;
    },
    get status() {
      return current;
    },
    send: (action) => {
      const target = sid;
      if (!target || disposed || closing) return Promise.reject(new Error("当前会话尚未连接或正在关闭。"));
      const submission = actions.then(async () => {
        if (sid !== target || disposed) throw new Error("原旅程会话已结束，动作未提交。");
        if (ownerKey) await api.actions(target, action, ownerKey);
        else await api.actions(target, action);
      });
      actions = submission.catch(() => undefined);
      return submission;
    },
    close: async () => {
      if (closing) return closing;
      if (disposed) return;
      closeRequested = true;
      const target = sid;
      const pendingOpen = opening;
      closing = actions.then(async () => {
        const pending = target ? undefined : await pendingOpen?.catch(() => undefined);
        const activeSid = target ?? pending?.sid;
        const activeKey = ownerKey ?? pending?.key;
        if (disposed) return;
        if (activeSid) {
          if (activeKey) await api.closeSession(activeSid, activeKey);
          else await api.closeSession(activeSid);
        }
        end();
      }).finally(() => { closing = undefined; });
      await closing;
    },
  };
}
