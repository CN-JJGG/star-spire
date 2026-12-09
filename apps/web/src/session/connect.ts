import type { Action } from "../protocol/actions";
import type { Frame } from "../protocol/frames";
import { api, ApiError, type FramesResponse } from "./http";

/**
 * PORT-CONTRACT §2 的长轮询客户端 —— 基线是 BridgeWindow.xaml.cs:60-64 的
 * `while(await client.StandardOutput.ReadLineAsync())` 帧循环，这里只把 stdin/stdout 换成 HTTP。
 *
 * 规矩：
 * - 每次请求带 `after=lastSeq`，重连后从断点续读，不丢帧、不重帧；
 * - 失败按 250ms 起、每次 ×2、封顶 4s 退避；成功后立刻复位到 250ms；
 * - 收到 `{"event":"closed","code":n}` 即视为会话结束（等价子进程退出），不再重连；
 * - `VITE_FIXTURES=1` 时不发任何网络请求，直接回放 src/fixtures。
 */
export type ConnectStatus = "idle" | "connecting" | "live" | "retrying" | "ended" | "fixtures";

export interface ConnectOptions {
  run: string;
  slot?: string;
  /** 每帧回调。seq 由这里补上（服务端帧本身不带 seq）。 */
  onFrame: (frame: Frame) => void;
  onStatus?: (status: ConnectStatus, detail?: string) => void;
  onOpenError?: (message: string) => void;
  /** 长轮询超时，默认 20000；后端上限 25000。 */
  timeoutMs?: number;
  /** 退出后是否继续重连（会话进程退出返回 410 时应为 false）。默认 false。 */
  reconnectAfterClose?: boolean;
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
  /** 发一个动作；断线时排队，连上后按序补发（会话进程不丢动作）。 */
  send(action: Action): Promise<void>;
  close(): Promise<void>;
}

const CLOSED_EVENT = "closed";
/** 出图与调试用：地址上有 ?fixtures=1 就让后端回放脚本（不需要 --fixtures 启动的那台）。 */
const wantsFixtures = () => typeof location !== "undefined" && new URLSearchParams(location.search).has("fixtures");
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

export async function connectSession(opts: ConnectOptions): Promise<SessionHandle> {
  const timeoutMs = Math.min(opts.timeoutMs ?? 20000, 25000);
  const status = (s: ConnectStatus, detail?: string) => opts.onStatus?.(s, detail);

  if (opts.fixtures) {
    // 离线回放：没有会话，没有 sid；send 只记日志不动网络。
    let seq = 0;
    let stopped = false;
    status("fixtures");
    void (async () => {
      while (!stopped) {
        const batch = await opts.fixtures!.next(seq);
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
    })();
    return {
      sid: null,
      get status() {
        return stopped ? "ended" : "fixtures";
      },
      send: async () => undefined,
      close: async () => {
        stopped = true;
      },
    };
  }

  let sid: string | null = null;
  let lastSeq = 0;
  let hasOpened = false;
  let closing: Promise<void> | undefined;
  let closeRequested = false;
  let saveRequest: Promise<unknown> | undefined;
  let current: ConnectStatus = "connecting";
  let disposed = false;
  const queue: Action[] = [];

  const setStatus = (s: ConnectStatus, detail?: string) => {
    current = s;
    status(s, detail);
  };

  const flush = async () => {
    while (queue.length) {
      const action = queue.shift()!;
      await api.actions(sid!, action);
    }
  };

  const handle = (frames: Frame[], next: number) => {
    for (const frame of frames) {
      if (frame.event === CLOSED_EVENT) {
        disposed = true;
        setStatus("ended");
      }
      lastSeq += 1;
      opts.onFrame({ ...frame, seq: lastSeq });
    }
    // 以服务端 next 为准续读：服务端可能一次性跳过了已消费的序号。
    if (Number.isFinite(next) && next > lastSeq) lastSeq = next;
  };

  const loop = async () => {
    let backoff = BACKOFF_START;
    while (!disposed) {
      try {
        if (!sid) {
          setStatus("connecting");
          const opened = await api.openSession({
            run: opts.run,
            ...(!hasOpened && opts.slot ? { slot: opts.slot } : {}),
            // 地址带 ?fixtures=1 时向本机任意后端要一局回放（后端按会话给回放，不必带 --fixtures 启动）。
            ...(wantsFixtures() ? { fixtures: true } : {}),
          });
          if (disposed) {
            await api.closeSession(opened.sid).catch(() => undefined);
            return;
          }
          hasOpened = true;
          sid = opened.sid;
          await flush();
        }
        setStatus("live");
        const res: FramesResponse = await api.frames(sid, lastSeq, timeoutMs);
        if (closing) await closing.catch(() => undefined);
        if (disposed) return;
        backoff = BACKOFF_START;
        handle(res.frames, res.next);
        if (disposed && !opts.reconnectAfterClose) return;
      } catch (err) {
        if (closing) await closing.catch(() => undefined);
        if (disposed) return;
        if (!hasOpened && opts.onOpenError) {
          setStatus("ended");
          opts.onOpenError(err instanceof Error ? err.message : String(err));
          return;
        }
        // 410：会话进程已退出，服务端不会再给帧（PORT-CONTRACT §2 末行）
        if (err instanceof ApiError && err.status === 410) {
          setStatus("ended", err.message);
          return;
        }
        // 会话本身没了（后端重启）→ 丢掉 sid 重开一局，从 after=0 续读
        if (err instanceof ApiError && err.status === 404 && sid) {
          if (closeRequested) {
            disposed = true;
            setStatus("ended");
            return;
          }
          sid = null;
          lastSeq = 0;
        }
        setStatus("retrying", err instanceof Error ? err.message : String(err));
        await sleep(backoff);
        backoff = Math.min(backoff * 2, BACKOFF_MAX);
      }
    }
  };

  void loop();

  return {
    get sid() {
      return sid;
    },
    get status() {
      return current;
    },
    send: async (action: Action) => {
      if (action.action === "save_prompt" || action.action === "save_slot") {
        if (!sid || disposed || closing) throw new Error("当前会话无法提交存档请求。");
        const target = sid;
        // A save cannot be silently dropped or replayed against another session.
        saveRequest = (saveRequest?.catch(() => undefined) ?? Promise.resolve()).then(() => api.actions(target, action));
        await saveRequest;
        return;
      }
      if (!sid) {
        queue.push(action);
        return;
      }
      queue.push(action);
      try {
        await flush();
      } catch {
        // 留在队列里，下一轮 live 时补发
      }
    },
    close: async () => {
      if (closing) return closing;
      if (!sid) {
        disposed = true;
        return;
      }
      closeRequested = true;
      const target = sid;
      closing = (saveRequest?.catch(() => undefined) ?? Promise.resolve()).then(() => api.closeSession(target)).then(() => {
        disposed = true;
        sid = null;
        setStatus("ended");
      }).finally(() => { closing = undefined; });
      await closing;
    },
  };
}
