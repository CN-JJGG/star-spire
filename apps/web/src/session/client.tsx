import { createContext, useContext, useEffect, useMemo, useRef, type ReactNode } from "react";
import type { Action } from "../protocol/actions";
import type { Frame } from "../protocol/frames";
import { clearPendingSlot } from "../shell/pendingSlot";
import { FIXTURE_SCRIPT, createFixturePlayer, isFixturesEnabled } from "../fixtures";
import { connectSession, type ConnectStatus, type SessionHandle } from "./connect";
import { frames } from "./store";

/**
 * 一个 App 生命周期内只有一条会话（BridgeWindow.xaml.cs:51 EnterCampaign 的 client 字段）。
 * 屏幕通过 useSession().send(...) 发动作 —— 这是**唯一**允许的出口，
 * 屏幕里不许自己 fetch（路由壳如此，后续屏幕也是如此）。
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
  children,
}: {
  run: string;
  slot?: string;
  children: ReactNode;
}) {
  const handle = useRef<SessionHandle | null>(null);
  const statusRef = useRef<ConnectStatus>("idle");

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
      fixtures: isFixturesEnabled() ? createFixturePlayer(FIXTURE_SCRIPT) : undefined,
      onFrame: (frame: Frame) => frames.push(frame),
      onStatus: (s) => {
        statusRef.current = s;
        frames.setConnected(s === "live" || s === "fixtures");
      },
    }).then((h) => {
      if (disposed) {
        void h.close();
      } else {
        handle.current = h;
        // 槽位已经交给后端（BridgeWindow.xaml.cs:121-123 的 argv[2]），一次性键用完即清
        clearPendingSlot();
      }
    });
    return () => {
      disposed = true;
      void handle.current?.close();
      handle.current = null;
    };
  }, [run, slot]);

  const api = useMemo<SessionApi>(
    () => ({
      send: (action) => {
        void handle.current?.send(action);
      },
      close: async () => {
        await handle.current?.close();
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
