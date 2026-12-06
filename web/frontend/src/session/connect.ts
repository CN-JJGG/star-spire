import { applyFrame, setState } from "./store";
import type { Action } from "../protocol/actions";

type Send = (a: Action) => void;

let socket: WebSocket | null = null;
let queue: Action[] = [];

function wsUrl(): string {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  // 查询串直接转给后端：?panel=shop 让 fixture 模式立刻推那块面板的帧（截图/联调用）。
  return `${proto}//${location.host}/ws${location.search}`;
}

/** 开发期离线模式：VITE_FIXTURES=1 直接回放 fixtures，不需要 Python 后端。 */
async function startFixtures(): Promise<Send> {
  const frames = await import("../fixtures/index");
  setState({ conn: "open", port: 0 });
  for (const frame of frames.frames) applyFrame(frame);
  return (a) => {
    console.info("[fixtures] action", a);
    const canned = frames.responses(a);
    if (canned) applyFrame(canned);
  };
}

const MAX_RETRY_MS = 4000;

/** 连接本机后端；断线按 250ms→4s 退避重连，重连成功后先把积压动作发出去。 */
export function connect(): () => void {
  window.addEventListener("beforeunload", () => socket?.close());
  if (import.meta.env.VITE_FIXTURES) {
    void startFixtures().then((send) => { sendRef = send; setState({ conn: "open" }); });
    return () => {};
  }
  let closed = false;
  let retry = 250;
  const open = () => {
    if (closed) return;
    setState({ conn: "connecting" });
    const ws = new WebSocket(wsUrl());
    socket = ws;
    ws.onopen = () => {
      retry = 250;
      setState({ conn: "open" });
      for (const a of queue.splice(0)) ws.send(JSON.stringify(a));
    };
    ws.onmessage = (ev) => {
      try { applyFrame(JSON.parse(String(ev.data)) as Record<string, unknown>); }
      catch (e) { console.error("[slay] bad frame", e, ev.data); }
    };
    ws.onclose = () => {
      socket = null;
      if (closed) return;
      setState({ conn: "closed" });
      setTimeout(open, retry);
      retry = Math.min(MAX_RETRY_MS, retry * 2);
    };
    ws.onerror = () => ws.close();
  };
  open();
  return () => { closed = true; socket?.close(); socket = null; };
}

let sendRef: Send | null = null;

export function send(a: Action) {
  if (sendRef) { sendRef(a); return; }
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(a));
  else queue.push(a);
}
