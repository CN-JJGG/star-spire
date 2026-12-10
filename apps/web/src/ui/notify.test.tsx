import { StrictMode, act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { frames } from "../session/store";
import { NoticeBridge } from "./notify";
import { overlay } from "./overlay";

it("每条 notice 只消费一次，并保留栈顶同文去重", () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  frames.reset();
  const root = createRoot(document.createElement("div"));
  const notice = (seq: number) => frames.push({ event: "notice", seq, message: "同一提示" });

  try {
    act(() => root.render(<StrictMode><NoticeBridge /></StrictMode>));
    notice(1);
    const first = overlay.getSnapshot().stack.at(-1);
    expect(first).toMatchObject({ payload: "同一提示", width: 530, height: 270 });

    notice(2);
    expect(overlay.getSnapshot().stack).toEqual([first]);

    const escape = new KeyboardEvent("keydown", { key: "Escape", cancelable: true });
    document.dispatchEvent(escape);
    expect(escape.defaultPrevented).toBe(true);
    expect(overlay.size).toBe(0);
    frames.push({ event: "console", seq: 3, message: "普通帧" });
    frames.push({ event: "wallet", seq: 4, credits: 100, creditFloor: 0 });
    frames.push({ event: "support", seq: 5, support: [], unclaimed: 0, gearEnabled: true });
    frames.setConnected(true);
    expect(overlay.size).toBe(0);

    notice(6);
    const next = overlay.getSnapshot().stack.at(-1);
    expect(next?.payload).toBe("同一提示");
    expect(next?.id).not.toBe(first?.id);
    overlay.closeTop();

    frames.reset();
    frames.setConnected(true);
    expect(overlay.size).toBe(0);
    notice(6);
    expect(overlay.topPayload()).toBe("同一提示");
    expect(overlay.getSnapshot().stack.at(-1)?.id).not.toBe(next?.id);
  } finally {
    act(() => root.unmount());
    while (overlay.size) overlay.closeTop();
    frames.reset();
    vi.unstubAllGlobals();
  }
});
