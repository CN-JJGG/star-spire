import { StrictMode, act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, expect, it, vi } from "vitest";
import { frames } from "../../session/store";
import { overlay } from "../../ui/overlay";
import { openConsole } from "./index";

const mocks = vi.hoisted(() => ({
  consoleCommand: vi.fn(),
  session: { status: "idle" as string, send: vi.fn() },
}));

vi.mock("../../session/client", () => ({ useSession: () => mocks.session }));
vi.mock("../../session/http", () => ({ api: { config: async () => ({}), consoleCommand: mocks.consoleCommand } }));

afterEach(() => {
  vi.resetAllMocks();
  mocks.session.status = "idle";
});

const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;

/** 和用户敲键盘一样：改值 + 冒泡 input（React 的受控输入只认这个）。 */
function type(input: HTMLInputElement, value: string) {
  act(() => {
    setValue.call(input, value);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

function press(target: HTMLElement, key: string) {
  act(() => {
    target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  });
}

/** 同上，但等这一轮的微任务跑完（确认口令后要等 consoleCommand 的 promise 落地）。 */
async function pressAsync(target: HTMLElement, key: string) {
  await act(async () => {
    target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  });
}

/** 把控制台浮窗挂进 jsdom（和 OverlayHost 一样走 overlay 栈，Esc 的归属才和真实环境一致）。 */
function mountConsole() {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  frames.reset();
  const host = document.createElement("div");
  document.body.append(host);
  const root = createRoot(host);
  openConsole();
  const entry = overlay.getSnapshot().stack.at(-1)!;
  act(() => root.render(<StrictMode>{entry.render({ close: () => overlay.close(entry.id) })}</StrictMode>));
  return {
    host,
    logLines: () => host.querySelector('[role="log"]')?.textContent?.split("\n"),
    commandInput: () => host.querySelector("input") as HTMLInputElement,
    passwordInput: () => host.querySelector('input[type="password"]') as HTMLInputElement | null,
    button: (label: string) =>
      [...host.querySelectorAll("button")].find((button) => button.textContent?.includes(label))!,
    close: () => {
      act(() => root.unmount());
      overlay.closeTop();
      host.remove();
      frames.reset();
      vi.unstubAllGlobals();
    },
  };
}

/** 受保护命令：敲进控制台 → 权限面板弹出 → 输入口令确认。 */
async function confirm(host: ReturnType<typeof mountConsole>, typed: string, password = "dev-secret") {
  type(host.commandInput(), typed);
  press(host.commandInput(), "Enter");
  const secret = host.passwordInput();
  expect(secret, `${typed} 应该要口令`).not.toBeNull();
  type(secret!, password);
  await pressAsync(secret!, "Enter");
}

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

it("作弊命令不做权限校验，照旧直发 session", () => {
  mocks.session.status = "live";
  const console = mountConsole();
  try {
    type(console.commandInput(), "/credits");
    press(console.commandInput(), "Enter");

    expect(mocks.session.send).toHaveBeenCalledWith({ action: "console", text: "/credits" });
    expect(mocks.consoleCommand).not.toHaveBeenCalled();
    expect(console.passwordInput()).toBeNull();
    expect(console.host.textContent).not.toContain("该命令需要开发者权限");
    expect(console.logLines()).toEqual(["> /credits"]);
  } finally {
    console.close();
  }
});

it("/unlock-mengsk 先进权限面板，确认后才调 consoleCommand 并通知选角页", async () => {
  mocks.session.status = "live";
  mocks.consoleCommand.mockResolvedValue({
    ok: true, command: "/unlock-mengsk", scope: "commander:mengsk", message: "蒙斯克已解锁。",
  });
  const unlocked = vi.fn();
  window.addEventListener("spire-main-unlocked", unlocked);
  const console = mountConsole();
  try {
    type(console.commandInput(), "/unlock-mengsk");
    press(console.commandInput(), "Enter");

    // 只弹面板：没发 session、没调接口、日志里也还没有这条命令
    expect(mocks.session.send).not.toHaveBeenCalled();
    expect(mocks.consoleCommand).not.toHaveBeenCalled();
    expect(console.host.querySelector('[role="log"]')?.textContent).toBe("");
    expect(console.host.textContent).toContain("该命令需要开发者权限");

    const secret = console.passwordInput()!;
    expect(secret.type).toBe("password");
    expect(document.activeElement).toBe(secret);

    type(secret, "open-sesame");
    await pressAsync(secret, "Enter");

    expect(mocks.consoleCommand).toHaveBeenCalledTimes(1);
    expect(mocks.consoleCommand).toHaveBeenCalledWith("/unlock-mengsk", "open-sesame");
    expect(mocks.session.send).not.toHaveBeenCalled();
    expect(unlocked).toHaveBeenCalledTimes(1);
    expect(console.logLines()).toEqual(["> /unlock-mengsk", "蒙斯克已解锁。"]);
    expect(console.host.textContent).not.toContain("open-sesame");
    expect(console.passwordInput()).toBeNull();
  } finally {
    window.removeEventListener("spire-main-unlocked", unlocked);
    console.close();
  }
});

it("口令错误时把服务端错误写进日志，不泄漏口令，面板收起", async () => {
  mocks.consoleCommand.mockRejectedValue(new Error("口令无效或无权执行该命令。"));
  const unlocked = vi.fn();
  window.addEventListener("spire-main-unlocked", unlocked);
  const console = mountConsole();
  try {
    await confirm(console, "/unlock-mengsk", "wrong-pass");

    expect(console.logLines()).toEqual(["> /unlock-mengsk", "口令无效或无权执行该命令。"]);
    expect(console.host.textContent).not.toContain("wrong-pass");
    expect(unlocked).not.toHaveBeenCalled();
    // 关掉面板，用户重新输入命令
    expect(console.passwordInput()).toBeNull();
    expect(document.activeElement).toBe(console.commandInput());
  } finally {
    window.removeEventListener("spire-main-unlocked", unlocked);
    console.close();
  }
});

it("Esc 和取消都只关权限面板：命令不执行，控制台还开着", () => {
  const console = mountConsole();
  try {
    type(console.commandInput(), "/unlock-mengsk");
    press(console.commandInput(), "Enter");
    const secret = console.passwordInput()!;
    type(secret, "half-typed");
    press(secret, "Escape");

    expect(console.passwordInput()).toBeNull();
    expect(overlay.getSnapshot().stack).toHaveLength(1);
    expect(mocks.consoleCommand).not.toHaveBeenCalled();
    expect(console.host.querySelector('[role="log"]')?.textContent).toBe("");

    type(console.commandInput(), "/unlock-mengsk");
    press(console.commandInput(), "Enter");
    act(() => console.button("取消").dispatchEvent(new MouseEvent("click", { bubbles: true })));

    expect(console.passwordInput()).toBeNull();
    expect(overlay.getSnapshot().stack).toHaveLength(1);
    expect(mocks.consoleCommand).not.toHaveBeenCalled();
    expect(mocks.session.send).not.toHaveBeenCalled();
  } finally {
    console.close();
  }
});

it("提交中挡住重复提交", async () => {
  let settle!: (value: unknown) => void;
  mocks.consoleCommand.mockImplementation(() => new Promise((resolve) => { settle = resolve; }));
  const console = mountConsole();
  try {
    type(console.commandInput(), "/unlock-mengsk");
    press(console.commandInput(), "Enter");
    const secret = console.passwordInput()!;
    type(secret, "dev-secret");
    press(secret, "Enter");
    press(secret, "Enter");

    expect(mocks.consoleCommand).toHaveBeenCalledTimes(1);
    expect(console.button("确认").disabled).toBe(true);

    // 提交中按 Esc 既不能把口令面板丢下，也不能把控制台一起关掉
    press(secret, "Escape");
    expect(console.passwordInput()).not.toBeNull();
    expect(overlay.getSnapshot().stack).toHaveLength(1);

    await act(async () => {
      settle({ ok: true, command: "/unlock-mengsk", scope: "commander:mengsk", message: "蒙斯克已解锁。" });
    });
    expect(console.logLines()).toEqual(["> /unlock-mengsk", "蒙斯克已解锁。"]);
    expect(console.passwordInput()).toBeNull();
  } finally {
    console.close();
  }
});

it("九条受保护命令都要口令，别名归一后按 scope 触发对应解锁事件", async () => {
  const cases = [
    { typed: "/unlock-kerrigan", sent: "/unlock-kerrigan", scope: "commander:kerrigan", event: "spire-main-unlocked" },
    { typed: "/unlock-artanis", sent: "/unlock-artanis", scope: "commander:artanis", event: "spire-main-unlocked" },
    { typed: "/unlock-mengsk", sent: "/unlock-mengsk", scope: "commander:mengsk", event: "spire-main-unlocked" },
    { typed: "/abathur-lab", sent: "/abathur-lab", scope: "experiment:abathur", event: "spire-abathur-unlocked" },
    { typed: "/unlock-abathur", sent: "/abathur-lab", scope: "experiment:abathur", event: "spire-abathur-unlocked" },
    { typed: "/dehaka-primal", sent: "/dehaka-primal", scope: "experiment:dehaka", event: "spire-dehaka-unlocked" },
    { typed: "/unlock-dehaka", sent: "/dehaka-primal", scope: "experiment:dehaka", event: "spire-dehaka-unlocked" },
    { typed: "/stukov-experiments", sent: "/stukov-experiments", scope: "experiment:stukov", event: "spire-stukov-unlocked" },
    { typed: "/unlock-stukov", sent: "/stukov-experiments", scope: "experiment:stukov", event: "spire-stukov-unlocked" },
  ];

  for (const item of cases) {
    vi.resetAllMocks();
    mocks.consoleCommand.mockResolvedValue({
      ok: true, command: item.sent, scope: item.scope, message: `${item.typed} 已解锁。`,
    });
    const fired = vi.fn();
    window.addEventListener(item.event, fired);
    const console = mountConsole();
    try {
      await confirm(console, item.typed, "dev-secret");

      expect(mocks.consoleCommand, item.typed).toHaveBeenCalledWith(item.sent, "dev-secret");
      expect(mocks.session.send, item.typed).not.toHaveBeenCalled();
      expect(fired, item.typed).toHaveBeenCalledTimes(1);
      expect(console.logLines(), item.typed).toEqual([`> ${item.sent}`, `${item.typed} 已解锁。`]);
    } finally {
      window.removeEventListener(item.event, fired);
      console.close();
    }
  }
});

it("/unlock-raynor 本地提示默认已解锁，不弹口令也不发请求", async () => {
  const console = mountConsole();
  try {
    await act(async () => {
      type(console.commandInput(), "/unlock-raynor");
      console.commandInput().dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    });
    await act(async () => { await Promise.resolve(); });
    expect(console.passwordInput()).toBeNull();
    expect(mocks.consoleCommand).not.toHaveBeenCalled();
    expect(mocks.session.send).not.toHaveBeenCalled();
    expect(console.logLines()).toEqual(["> /unlock-raynor", "雷诺已默认解锁，无需解锁命令。"]);
  } finally {
    console.close();
  }
});

it("scope 认不出来时按命令自己登记的 scope 兜底刷新界面", async () => {
  mocks.consoleCommand.mockResolvedValue({
    ok: true, command: "/unlock-mengsk", scope: "unknown:scope", message: "蒙斯克已解锁。",
  });
  const unlocked = vi.fn();
  window.addEventListener("spire-main-unlocked", unlocked);
  const console = mountConsole();
  try {
    await confirm(console, "/unlock-mengsk");
    expect(unlocked).toHaveBeenCalledTimes(1);
  } finally {
    window.removeEventListener("spire-main-unlocked", unlocked);
    console.close();
  }
});

it("命令输入自动显示猜测候选，Tab / Shift+Tab 循环补全", () => {
  const console = mountConsole();
  try {
    const input = console.commandInput();
    type(input, "/un");
    const hints = () => console.host.querySelector('[aria-label="命令补全"]')?.textContent ?? "";
    expect(hints()).toContain("Tab 补全");
    expect(hints()).toContain("/unlock-kerrigan");

    const tab = (shiftKey = false, composing = false) => {
      act(() => {
        input.dispatchEvent(new KeyboardEvent("keydown", {
          key: "Tab", shiftKey, isComposing: composing, bubbles: true, cancelable: true,
        }));
      });
    };

    tab();
    const first = input.value;
    expect(first).toBe("/unlock-raynor");
    tab();
    expect(input.value).not.toBe(first);
    tab(true);
    expect(input.value).toBe(first);

    // 输入法组合中不抢 Tab
    type(input, "/cr");
    const before = input.value;
    tab(false, true);
    expect(input.value).toBe(before);

    // 已经进入参数后不再提示命令候选
    type(input, "/credits 100");
    expect(console.host.querySelector('[aria-label="命令补全"]')).toBeNull();
  } finally {
    console.close();
  }
});

it("候选窗参考 MC：行内预览与语法着色、方向键/滚轮选择、Enter 补全、点击接受、Esc 先收候选", () => {
  const console = mountConsole();
  try {
    const input = console.commandInput();
    const panel = () => console.host.querySelector('[aria-label="命令补全"]');
    const options = () => [...console.host.querySelectorAll('[role="option"]')];
    const preview = () => console.host.querySelector('[aria-label="命令预览"]')?.textContent ?? "";

    type(input, "/un");
    expect(panel()).not.toBeNull();
    expect(preview()).toContain("/unlock-raynor");
    expect(preview()).toContain("Tab 补全");
    expect(panel()?.textContent).toContain("用法");
    expect(panel()?.textContent).toContain("/unlock-raynor");
    expect(options()[0].getAttribute("aria-selected")).toBe("true");

    // 方向键移动选择但先不改输入，预览跟着更新；PageDown / 滚轮走同一套选择
    press(input, "ArrowDown");
    expect(options()[1].getAttribute("aria-selected")).toBe("true");
    expect(preview()).toContain("/unlock-kerrigan");
    expect(input.value).toBe("/un");
    const list = console.host.querySelector('[aria-label="命令候选"]')!;
    const wheel = new WheelEvent("wheel", { deltaY: 1, bubbles: true, cancelable: true });
    act(() => { list.dispatchEvent(wheel); });
    expect(wheel.defaultPrevented).toBe(true);
    expect(options()[2].getAttribute("aria-selected")).toBe("true");

    // Enter 接受当前选中候选，不直接执行命令
    press(input, "Enter");
    expect(input.value).toBe("/unlock-artanis");
    expect(mocks.session.send).not.toHaveBeenCalled();
    expect(console.passwordInput()).toBeNull();
    expect(preview()).toContain("Tab 切换");

    // 第一次 Esc 只收起候选窗，控制台仍开着；输入保持不变
    press(input, "Escape");
    expect(panel()).toBeNull();
    expect(overlay.getSnapshot().stack).toHaveLength(1);
    expect(input.value).toBe("/unlock-artanis");

    // 鼠标点击候选接受；mousedown 不抢输入焦点
    type(input, "/cred");
    expect(panel()?.textContent).toContain("/credits");
    expect(panel()?.textContent).toContain("[数量]");
    const first = options()[0];
    const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
    act(() => { first.dispatchEvent(down); });
    expect(down.defaultPrevented).toBe(true);
    act(() => { first.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
    expect(input.value).toBe("/credits");
  } finally {
    console.close();
  }
});

it("在控制台输入框里按 ~ 只输入字符，不关窗", () => {
  const console = mountConsole();
  try {
    const input = console.commandInput();
    input.focus();
    for (const [key, code] of [["`", "Backquote"], ["~", "Backquote"], ["Process", "Backquote"]]) {
      act(() => {
        input.dispatchEvent(new KeyboardEvent("keydown", {
          key, code, isComposing: key === "Process", bubbles: true, cancelable: true,
        }));
      });
    }
    expect(overlay.getSnapshot().stack).toHaveLength(1);
  } finally {
    console.close();
  }
});

it("阿巴瑟解锁事件的 detail 是 null（选角页据此只刷新解锁态）", async () => {
  mocks.consoleCommand.mockResolvedValue({
    ok: true, command: "/abathur-lab", scope: "experiment:abathur", message: "阿巴瑟已解锁。",
  });
  let detail: unknown = "unset";
  const listener = (event: Event) => { detail = (event as CustomEvent).detail; };
  window.addEventListener("spire-abathur-unlocked", listener);
  const console = mountConsole();
  try {
    await confirm(console, "/unlock-abathur");
    expect(detail).toBeNull();
  } finally {
    window.removeEventListener("spire-abathur-unlocked", listener);
    console.close();
  }
});
