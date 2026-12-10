import { StrictMode, act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";
import { frames } from "../../session/store";
import { overlay } from "../../ui/overlay";
import { openConsole } from "./index";

vi.mock("../../session/client", () => ({ useSession: () => ({ status: "idle" }) }));
vi.mock("../../session/http", () => ({ api: { config: async () => ({}) } }));

it("回放历史，缓冲区满后继续追加，并保留 reset 前的本地回显和已显示日志", () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  frames.reset();
  const host = document.createElement("div");
  document.body.append(host);
  const root = createRoot(host);
  const push = (message: string) => frames.push({ event: "console", seq: 0, message });
  const logLines = () => host.querySelector('[role="log"]')?.textContent?.split("\n");

  try {
    const history = Array.from({ length: 650 }, (_, i) => `历史 ${i}`);
    history.forEach(push);
    openConsole();
    const entry = overlay.getSnapshot().stack.at(-1)!;
    act(() => root.render(<StrictMode>{entry.render({ close: () => overlay.close(entry.id) })}</StrictMode>));
    expect(logLines()).toEqual(history);

    act(() => {
      push("新增一");
      push("新增二\n第二行  ");
    });
    expect(logLines()).toEqual([...history.slice(3), "新增一", "新增二", "第二行"]);

    const input = host.querySelector("input")!;
    const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    act(() => {
      setValue.call(input, "test");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    act(() => input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true })));
    expect(logLines()?.slice(-2)).toEqual(["> test", "读取或开始旅程后可执行战役命令。"]);

    const beforeReset = logLines()!;
    const nextSession = Array.from({ length: 650 }, (_, i) => `新会话 ${i}`);
    // reset 和新帧在同一批提交时，屏幕不会看到中间的空数组。
    act(() => {
      frames.reset();
      nextSession.slice(0, 2).forEach(push);
    });
    expect(logLines()).toEqual([...beforeReset.slice(2), ...nextSession.slice(0, 2)]);
    act(() => nextSession.slice(2).forEach(push));
    expect(logLines()).toEqual(nextSession);

    act(() => {
      frames.reset();
      history.forEach(push);
    });
    expect(logLines()).toEqual(history);
  } finally {
    act(() => root.unmount());
    overlay.closeTop();
    host.remove();
    frames.reset();
    vi.unstubAllGlobals();
  }
});
