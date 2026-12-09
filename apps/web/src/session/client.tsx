import { createContext, useContext, useEffect, useMemo, useRef, type ReactNode } from "react";
import type { Action } from "../protocol/actions";
import type { Frame } from "../protocol/frames";
import { FIXTURE_SCRIPT, createFixturePlayer, isFixturesEnabled } from "../fixtures";
import { connectSession, type ConnectStatus, type SessionHandle } from "./connect";
import { frames } from "./store";
import { showNotice } from "../ui/notify";

/**
 * 一个 App 生命周期内只有一条会话（BridgeWindow.xaml.cs:51 EnterCampaign 的 client 字段）。
 * 屏幕通过 useSession().send(...) 发动作 —— 这是**唯一**允许的出口，
 * 屏幕不自行 fetch（路由壳如此，后续屏幕也是如此）。
 */
export interface SessionApi {
  send(action: Action): void;
  close(): Promise<void>;
  status: ConnectStatus;
}

const SessionContext = createContext<SessionApi | null>(null);

export function SessionProvider({
  run,
  slot,
  loadKey,
  onOpenError,
  children,
}: {
  run: string;
  slot?: string;
  loadKey?: string;
  onOpenError?: (message: string) => void;
  children: ReactNode;
}) {
  const handle = useRef<SessionHandle | null>(null);
  const statusRef = useRef<ConnectStatus>("idle");
  const openError = useRef(onOpenError);
  openError.current = onOpenError;

  useEffect(() => {
    // 没有 run 就没有会话：/home、/saves、/settings 不该白开一个后端进程。
    if (!run) {
      statusRef.current = "idle";
      frames.setConnected(false);
      return;
    }
    let disposed = false;
    frames.reset();
    void connectSession({
      run,
      slot,
      onOpenError: loadKey ? (message) => { if (!disposed) openError.current?.(message); } : undefined,
      fixtures: isFixturesEnabled() ? createFixturePlayer(FIXTURE_SCRIPT) : undefined,
      onFrame: (frame: Frame) => { if (!disposed) frames.push(frame); },
      onStatus: (s) => {
        if (disposed) return;
        statusRef.current = s;
        frames.setConnected(s === "live" || s === "fixtures");
      },
    }).then((h) => {
      if (disposed) {
        void h.close().catch(() => undefined);
      } else {
        handle.current = h;
      }
    });
    return () => {
      disposed = true;
      void handle.current?.close().catch(() => undefined);
      handle.current = null;
    };
  }, [run, slot, loadKey]);

  const api = useMemo<SessionApi>(
    () => ({
      send: (action) => {
        void handle.current?.send(action).catch((error: unknown) => {
          showNotice(error instanceof Error ? error.message : String(error), "无法提交存档请求");
        });
      },
      close: async () => {
        await handle.current?.close();
        frames.reset();
      },
      get status() {
        return statusRef.current;
      },
    }),
    [],
  );

  return <SessionContext.Provider value={api}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionApi {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession() 只能在 <SessionProvider> 内使用");
  return ctx;
}
