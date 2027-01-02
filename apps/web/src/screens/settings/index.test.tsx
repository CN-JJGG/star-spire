import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { SessionProvider } from "../../session/client";
import { applyDisplay, DEFAULT_DISPLAY } from "./display";
import SettingsScreen from "./index";

/**
 * 设置页「画面」页的「控件尺寸」行：读 slay_display.json 的 control_scale → 下拉选档 → 应用写回并套用，
 * 写盘失败时回滚到打开设置前的档位（OptionsDialog.cs:122 的恢复路径）。
 */
let host: HTMLDivElement;
let root: Root;
let saved: Record<string, unknown>[] = [];
let failSave = false;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  vi.stubGlobal("matchMedia", (media: string) => ({
    media, matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {},
  }));
  saved = [];
  failSave = false;
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    if (url.startsWith("/api/config/slay_display")) {
      if (init?.method === "PUT") {
        if (failSave) return new Response("写入被拒绝", { status: 500 });
        saved.push(JSON.parse(String(init.body ?? "{}")) as Record<string, unknown>);
        return Response.json({});
      }
      return Response.json({ control_scale: 130, unknown_key: "保留" });
    }
    if (url.startsWith("/api/install")) return Response.json({ path: "" });
    return Response.json({});
  });
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => {
    root.unmount();
    applyDisplay(DEFAULT_DISPLAY);
  });
  host.remove();
  vi.unstubAllGlobals();
});

/** 让 fetch 的几条微任务与随后的 setState 都跑完。 */
async function flush() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

async function mount() {
  await act(async () => {
    root.render(
      <MemoryRouter>
        <SessionProvider run="">
          <SettingsScreen />
        </SessionProvider>
      </MemoryRouter>,
    );
  });
  await flush(); // 读完 slay_display + install 才出表单
}

const scaleVar = () => document.documentElement.style.getPropertyValue("--ss-control-scale");

/** 「控件尺寸」那一行（HudField 的标签 + 下拉）。 */
function scaleRow(): HTMLElement {
  const row = [...host.querySelectorAll<HTMLElement>(".ss-hud-field")]
    .find((field) => field.textContent?.includes("控件尺寸"));
  if (!row) throw new Error("画面页里找不到「控件尺寸」行");
  return row;
}

/** 打开下拉、点中某一档（monohud Select 的选项挂在 Provider 的容器里）。 */
async function pickScale(title: string) {
  const trigger = scaleRow().querySelector<HTMLElement>('[role="combobox"]');
  if (!trigger) throw new Error("「控件尺寸」行里找不到下拉");
  await act(async () => trigger.click());
  const option = [...host.querySelectorAll<HTMLElement>('[role="option"]')]
    .find((item) => item.textContent?.includes(title));
  if (!option) throw new Error("下拉里找不到选项：" + title);
  await act(async () => option.click());
}

const footerButton = (label: string) => {
  const button = [...host.querySelectorAll("button")].find((item) => item.textContent?.trim() === label);
  if (!button) throw new Error("找不到按钮：" + label);
  return button;
};

it("画面页可以选控件尺寸：应用后写回 control_scale 并套用全局缩放", async () => {
  await mount();
  // slay_display.json 里的 130 读成「特大 130%」
  const trigger = scaleRow().querySelector<HTMLElement>('[role="combobox"]')!;
  expect(trigger.textContent).toContain("特大 130%");

  await pickScale("超大 150%");
  expect(scaleRow().querySelector<HTMLElement>('[role="combobox"]')!.textContent).toContain("超大 150%");

  await act(async () => footerButton("应用").click());
  await flush();

  expect(saved.at(-1)).toMatchObject({ control_scale: 150, unknown_key: "保留" });
  expect(scaleVar()).toBe("1.5");
});

it("画面页的「星际争霸 II 显示模式」下拉提供窗口化/全屏无边框/全屏并写回", async () => {
  await mount();
  const row = [...host.querySelectorAll<HTMLElement>(".ss-hud-field")]
    .find((field) => field.textContent?.includes("星际争霸 II 显示模式"));
  if (!row) throw new Error("画面页里找不到「星际争霸 II 显示模式」行");
  const trigger = row.querySelector<HTMLElement>('[role="combobox"]');
  if (!trigger) throw new Error("找不到显示模式下拉");
  expect(trigger.textContent).toContain("全屏无边框");

  await act(async () => trigger.click());
  const options = [...host.querySelectorAll<HTMLElement>('[role="option"]')];
  const labels = options.map((item) => item.textContent ?? "");
  expect(labels.some((text) => text.includes("窗口化"))).toBe(true);
  expect(labels.some((text) => text.includes("全屏无边框"))).toBe(true);
  expect(labels.some((text) => text.trim() === "全屏" || text.endsWith("全屏"))).toBe(true);
  const option = options.find((item) => item.textContent?.includes("窗口化"));
  if (!option) throw new Error("找不到窗口化选项");
  await act(async () => option.click());
  expect(trigger.textContent).toContain("窗口化");

  await act(async () => footerButton("应用").click());
  await flush();
  expect(saved.at(-1)).toMatchObject({ game_display_mode: "windowed", game_fullscreen: false, game_windowed: true });
});

it("应用失败时回滚到打开设置前的控件尺寸", async () => {
  await mount();
  await pickScale("超大 150%");
  failSave = true;
  await act(async () => footerButton("应用").click());
  await flush();

  expect(saved).toHaveLength(0);
  expect(scaleVar()).toBe("1.3"); // 130% = 打开设置前的那一档
});
