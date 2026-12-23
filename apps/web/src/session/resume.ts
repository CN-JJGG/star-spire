import { api, ApiError, type SessionOpen } from "./http";

interface Ticket {
  key: string;
  slot?: string;
  sid?: string;
}

const prefix = "star-spire.session.v1.";
const tickets = new Map<string, Ticket>();
const opening = new Map<string, { slot?: string; result: Promise<SessionOpen> }>();

function read(run: string): Ticket | undefined {
  const cached = tickets.get(run);
  if (cached) return cached;
  try {
    const raw = sessionStorage.getItem(prefix + run);
    if (raw) {
      const ticket = JSON.parse(raw) as Ticket;
      if (typeof ticket?.key === "string" && /^[a-f0-9]{32}$/.test(ticket.key) &&
          (ticket.slot === undefined || typeof ticket.slot === "string") &&
          (ticket.sid === undefined || typeof ticket.sid === "string")) {
        tickets.set(run, ticket);
        return ticket;
      }
    }
  } catch { /* Storage can be disabled or contain an obsolete entry. */ }
}

function remember(run: string, ticket?: Ticket): void {
  if (ticket) tickets.set(run, ticket);
  else tickets.delete(run);
  try {
    if (ticket) sessionStorage.setItem(prefix + run, JSON.stringify(ticket));
    else sessionStorage.removeItem(prefix + run);
  } catch { /* Keep the in-page ticket when storage is unavailable. */ }
}

export function forgetResumableSession(run: string, sid: string): void {
  if (read(run)?.sid === sid) remember(run);
}

/** 会话打开结果与本次使用的续接键；后续会话请求携带该键，用于识别被接管的旧窗口。 */
export type ResumableOpen = SessionOpen & { key?: string };

export function openResumableSession(run: string, slot?: string, fixtures?: boolean): Promise<ResumableOpen> {
  if (fixtures) return api.openSession({ run, ...(slot ? { slot } : {}), fixtures: true });
  const pending = opening.get(run);
  if (pending) {
    if (!slot || pending.slot === slot) return pending.result;
    return Promise.reject(new ApiError(409, "旅程正在打开，请稍后再读取分存档。"));
  }

  const previous = read(run);
  const resume = previous && (!slot || slot === previous.slot);
  const ticket = resume ? previous : {
    key: Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, "0")).join(""),
    slot,
  };
  // 首包可能未送达，也可能只丢了回复。未确认时保留原 key 和 slot，由服务端先判同键再恢复存档。
  if (!resume) remember(run, ticket);
  // Confirmed tickets resume current progress on refresh, but an explicit selection
  // must still name its slot in case the server has to start a new session.
  const requestedSlot = slot || (!ticket.sid ? ticket.slot : undefined);
  const body = { run, ...(requestedSlot ? { slot: requestedSlot } : {}) };
  const result = api.openSession(body, ticket.key).then((opened) => {
    if (read(run)?.key === ticket.key) remember(run, { ...ticket, sid: opened.sid });
    return { ...opened, key: ticket.key };
  }, (err: unknown) => {
    // 这些响应明确拒绝了本次打开。释放未确认的票，让下一次显式读档创建新意图。
    if (!ticket.sid && err instanceof ApiError && [400, 404, 409].includes(err.status)) {
      remember(run, resume ? undefined : previous);
    }
    throw err;
  }).finally(() => { opening.delete(run); });
  opening.set(run, { slot: ticket.slot, result });
  return result;
}
