// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { Link, MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import routeFixture from "../../fixtures/json/01-route.json";
import type { ChoicesFrame, RouteFrame, ShopFrame } from "../../protocol/frames";
import RouteScreen from "../../screens/route";
import ConsoleScreen from "../../screens/console";
import SetupScreen from "../../screens/setup";
import StoryScreen from "../../screens/story";
import { SessionProvider } from "../../session/client";
import { frames } from "../../session/store";
import { overlay, OverlayHost } from "../../ui/overlay";
import { FrameRouter } from "../FrameRouter";
import { SessionChrome } from "../SessionChrome";
import { applyDisplay, DEFAULT_DISPLAY, readDisplay } from "../../screens/settings/display";

const relic = { id: "relic", title: "初始神器样本", description: "样本说明" };
let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  // monohud 的 Panel 用 ResizeObserver 量尺寸，卸载时调 unobserve —— 桩里缺了它，菜单一卸载就抛
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect() {}
  });
  vi.stubGlobal("fetch", async () => Response.json({ items: [] }));
  vi.stubGlobal("matchMedia", (media: string) => ({
    media, matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  frames.reset();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(async () => {
  await act(async () => {
    while (overlay.size) overlay.closeTop();
    root.unmount();
    applyDisplay(DEFAULT_DISPLAY);
  });
  host.remove();
  vi.unstubAllGlobals();
});

function SettingsStub() {
  const navigate = useNavigate();
  return <button onClick={() => navigate(-1)}>关闭测试设置</button>;
}

async function mount(path: string, followFrames = false) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <SessionProvider run="">
          <main data-main>
            <Routes>
              <Route path="/setup" element={<SetupScreen />} />
              <Route path="/settings" element={<SettingsStub />} />
              <Route path="/session/:run/route" element={<RouteScreen />} />
              <Route path="/session/:run/story" element={<StoryScreen />} />
              <Route path="/session/:run/shop" element={<div data-screen="shop"><SessionChrome /></div>} />
              <Route path="/session/:run/inventory" element={<div data-screen="inventory"><SessionChrome /></div>} />
              <Route path="/session/:run/console" element={<ConsoleScreen />} />
            </Routes>
          </main>
          <OverlayHost />
          {followFrames && <FrameRouter />}
          <Link to="/session/demo/shop">前往测试商店</Link>
        </SessionProvider>
      </MemoryRouter>,
    );
  });
}

function escape(repeat = false) {
  act(() => document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true, repeat })));
}

function press(key: string, init: KeyboardEventInit = {}, target: HTMLElement = document.body) {
  act(() => target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...init })));
}

it("旅程快捷键只执行一次，浮窗、输入框和正在进行的关卡优先", async () => {
  await mount("/session/demo/route");
  act(() => frames.push({ ...routeFixture, running: false, event: "route", seq: 1 } as RouteFrame));
  press("F2");
  expect(host.querySelector('[data-screen="inventory"]')).not.toBeNull();
  const input = host.appendChild(document.createElement("input"));
  press("F3", {}, input);
  press("F3", { repeat: true });
  // 默认控制台热键是 ~ 键（Backquote）：即使输入法组合中（key=Process）也要能打开/关闭
  const backquote = { code: "Backquote", isComposing: true };
  press("Process", backquote);
  expect(overlay.size).toBe(1);
  press("Process", { ...backquote, repeat: true });
  press("F3");
  expect(overlay.size).toBe(1);
  expect(host.querySelector('[data-screen="inventory"]')).not.toBeNull();
  press("Process", backquote);
  expect(overlay.size).toBe(0);
  press("F3");
  expect(host.querySelector('[data-screen="shop"]')).not.toBeNull();
  act(() => frames.push({ ...routeFixture, running: true, event: "route", seq: 2 } as RouteFrame));
  press("F2");
  expect(host.querySelector('[data-screen="shop"]')).not.toBeNull();
});

it("自定义手势替换默认键并保留 Esc", async () => {
  applyDisplay(readDisplay({ menu_hotkey: "f7", shop_hotkey: "ctrl+shift+1" }));
  frames.push({ ...routeFixture, running: false, event: "route", seq: 1 } as RouteFrame);
  await mount("/session/demo/route");
  press("F7");
  expect(overlay.size).toBe(1);
  escape();
  press("F3");
  expect(host.querySelector('[data-screen="shop"]')).toBeNull();
  press("!", { code: "Digit1", ctrlKey: true, shiftKey: true });
  expect(host.querySelector('[data-screen="shop"]')).not.toBeNull();
});

it("旧配置的重复按键和修饰键顺序不会导致操作互相覆盖", () => {
  const { keys } = readDisplay({ inventory_hotkey: "F3", console_hotkey: "shift+ctrl+1", shop_hotkey: "ctrl+shift+1" });
  expect(new Set(Object.values(keys)).size).toBe(4);
  expect(keys.inventory_hotkey).toBe("f3");
  expect(keys.shop_hotkey).toBe("ctrl+shift+1");
});

const gift: ChoicesFrame = {
  event: "choices", seq: 2, mission: 1, title: "初始馈赠", scene: "gift", ancient: "ouros", story: "选择初始神器。", options: [relic],
};
const catalog: ChoicesFrame = {
  event: "choices", seq: 2, mission: 1, title: "阶层馈赠", command: "choose", layout: "cards", unit: false, navigation: [], options: [relic],
};

it.each(["route", "shop", "inventory", "story"])("%s 顶栏显示旅程名，旧帧和空名称回退到存档标识", async (screen) => {
  await mount("/session/demo/" + screen);
  let seq = 0;
  for (const [journeyName, expected] of [[undefined, "demo"], ["  星际旅程  ", "星际旅程"], ["  ", "demo"]] as const) {
    act(() => {
      frames.push({ ...routeFixture, event: "route", seq: ++seq, journeyName } as RouteFrame);
      if (screen === "story") frames.push({ ...gift, seq: ++seq });
    });
    const title = host.querySelector(".ss-tb__title");
    expect(title?.textContent).toBe(expected);
    expect(title?.getAttribute("title")).toBe(expected);
  }
});

it.each([gift, catalog])("神器选择打开菜单时保留选项，关闭后可以继续选择 ($title)", async (choices) => {
  await mount("/session/demo/story");
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame);
    frames.push(choices);
  });
  const selection = () => host.querySelector(choices.scene ? '[data-story="encounter"]' : '[data-story="cards"]');
  expect(selection()?.textContent).toContain(relic.title);

  escape();
  expect(overlay.size).toBe(1);
  expect(document.querySelector('[role="dialog"]')?.textContent).toContain("手动存档");
  expect(selection()?.textContent).toContain(relic.title);
  escape(true);
  expect(overlay.size).toBe(1);
  escape();
  expect(overlay.size).toBe(0);
  expect(selection()?.textContent).toContain(relic.title);
});

it("新选择帧替换旧面板，卡片与列表只显示其一", async () => {
  await mount("/session/demo/route", true);
  const panels = () => Array.from(host.querySelectorAll("[data-story]"), (node) => node.getAttribute("data-story"));
  const route = { ...routeFixture, event: "route", seq: 1 } as RouteFrame;
  act(() => { frames.push(route); frames.push(gift); });
  expect(panels()).toEqual(["encounter"]);

  act(() => frames.push({ ...catalog, seq: 3 }));
  expect(panels()).toEqual(["cards"]);

  act(() => frames.push({
    event: "choices", seq: 4, mission: 0, title: "战后军需补给", command: "reward", layout: "list", unit: false, refresh: null, options: [relic],
  }));
  expect(panels()).toEqual(["room"]);

  act(() => frames.push({ event: "choices", seq: 5, mission: 0, title: "待领取物资", command: "collect", options: [relic] }));
  expect(panels()).toEqual(["room"]);
  expect(host.textContent).toContain("待领取物资");

  act(() => frames.push({ ...route, seq: 6 }));
  expect(panels()).toEqual([]);
  expect(host.querySelector('[data-screen="route"]')).not.toBeNull();
});

it("星图 Esc 菜单与运行日志关窗后都保留原星图", async () => {
  await mount("/session/demo/route", true);
  act(() => frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame));
  const map = host.querySelector('[data-screen="route"]');
  expect(map?.textContent).toContain("自由之翼：解放日");

  escape();
  expect(overlay.size).toBe(1);
  escape();
  expect(overlay.size).toBe(0);
  expect(host.querySelector('[data-screen="route"]')).toBe(map);

  escape();
  const consoleButton = [...document.querySelectorAll('[role="dialog"] button')]
    .find((button) => button.textContent?.includes("运行日志")) as HTMLButtonElement;
  act(() => consoleButton.click());
  expect(document.querySelector('[aria-label="控制台与运行日志"]')).not.toBeNull();
  escape();
  expect(overlay.size).toBe(0);
  expect(host.querySelector('[data-screen="route"]')).toBe(map);
});

it("事件内 Esc 查看航线，再按 Esc 可以打开旅程菜单", async () => {
  await mount("/session/demo/story");
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame);
    frames.push({ event: "choices", seq: 2, mission: 1, title: "事件", scene: "event", preview: false, art: "", story: "选择行动。", options: [relic] });
  });
  expect(host.querySelector('[data-story="encounter"]')).not.toBeNull();
  escape();
  expect(host.querySelector('[data-story="encounter"]')).toBeNull();
  expect(host.textContent).toContain("返回事件");
  expect(host.textContent).toContain("自由之翼：解放日");
  expect(overlay.size).toBe(0);
  escape();
  expect(overlay.size).toBe(1);
  escape();
  expect(overlay.size).toBe(0);
  expect(host.textContent).toContain("返回事件");
});

const routePreviewScenes: ChoicesFrame[] = [
  gift,
  { ...gift, scene: "event", title: "事件", ancient: undefined, preview: false, art: "" },
  { ...gift, scene: "outcome", title: "事件结算", ancient: undefined, art: "", options: [] },
];

it.each(routePreviewScenes)("查看航线后可返回原场景 ($title)", async (choice) => {
  await mount("/session/demo/story");
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame);
    frames.push(choice);
  });
  const encounter = () => host.querySelector('[data-story="encounter"]');
  const chart = host.querySelector(".ss-chart")?.parentElement;
  const click = (label: string) => act(() => {
    [...host.querySelectorAll("button")].find((button) => button.textContent?.includes(label))!.click();
  });
  const original = encounter()?.textContent;
  expect(original).toBeTruthy();
  expect(chart?.getAttribute("aria-hidden")).toBe("true");
  click("查看航线");
  expect(encounter()).toBeNull();
  expect(chart?.getAttribute("aria-hidden")).toBe("false");
  click("返回事件");
  expect(encounter()?.textContent).toBe(original);
  expect(chart?.getAttribute("aria-hidden")).toBe("true");
});

it("事件返回星图时，同批控制台帧不会吞掉跳转", async () => {
  await mount("/session/demo/route", true);
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame);
    frames.push(gift);
    frames.push({ event: "console", seq: 3, message: "事件日志" });
  });
  expect(host.querySelector('[data-story="encounter"]')).not.toBeNull();
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 4 } as RouteFrame);
    frames.push({ event: "console", seq: 5, message: "航线日志" });
  });
  expect(host.querySelector('[data-screen="story"]')).toBeNull();
  expect(host.querySelector('[data-screen="route"]')?.textContent).toContain("自由之翼：解放日");
});

it("事件菜单进入设置后收到新航线，关闭设置时恢复星图", async () => {
  await mount("/session/demo/story", true);
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame);
    frames.push(gift);
  });
  escape();
  const settingsButton = [...document.querySelectorAll('[role="dialog"] button')]
    .find((button) => button.textContent?.includes("设置")) as HTMLButtonElement;
  act(() => settingsButton.click());
  expect(host.textContent).toContain("关闭测试设置");
  act(() => {
    frames.push({ ...routeFixture, event: "route", seq: 3 } as RouteFrame);
    frames.push({ event: "console", seq: 4, message: "航线日志" });
  });
  act(() => [...host.querySelectorAll("button")].find((button) => button.textContent === "关闭测试设置")!.click());
  expect(host.querySelector('[data-screen="story"]')).toBeNull();
  expect(host.querySelector('[data-screen="route"]')?.textContent).toContain("自由之翼：解放日");
});

it("商店顶栏显示最新确认的余额，新航线可以覆盖旧报价", async () => {
  await mount("/session/demo/shop");
  const route = { ...routeFixture, event: "route", seq: 1, credits: 1000 } as RouteFrame;
  const shop = { event: "shop", seq: 2, credits: 750, creditFloor: 0 } as ShopFrame;
  const balance = () => host.querySelector(".ss-tb__credits")?.textContent;
  act(() => frames.push(route));
  expect(balance()).toBe("1000");
  act(() => frames.push(shop));
  expect(balance()).toBe("750");
  act(() => frames.push({ ...route, seq: 3, credits: 900 }));
  expect(balance()).toBe("900");
});

it("已经显示星图的路由帧不会把商店跳转拉回星图", async () => {
  await mount("/session/demo/route", true);
  act(() => frames.push({ ...routeFixture, event: "route", seq: 1 } as RouteFrame));
  act(() => host.querySelector("a")!.click());
  expect(host.querySelector('[data-screen="shop"]')).not.toBeNull();
  act(() => frames.push({ ...routeFixture, event: "route", seq: 2 } as RouteFrame));
  expect(host.querySelector('[data-screen="route"]')).not.toBeNull();
});

it("指挥官页先关闭页内对话框，再打开不含存档入口的菜单", async () => {
  await mount("/setup");
  const setup = host.querySelector('[data-screen="setup"]');
  expect(setup?.textContent).toContain("选择指挥官");
  const mode = [...setup!.querySelectorAll("button")].find((button) => button.textContent?.includes("冒险模式"));
  expect(mode).toBeDefined();
  act(() => mode!.click());
  expect(setup?.textContent).toContain("模式选择");

  escape();
  expect(setup?.textContent).not.toContain("模式选择");
  expect(overlay.size).toBe(0);
  escape();
  const menu = document.querySelector('[role="dialog"]')?.textContent;
  expect(menu).toContain("继续旅程");
  expect(menu).toContain("返回主菜单");
  expect(menu).not.toContain("存档");
  escape();
  expect(overlay.size).toBe(0);
  expect(setup?.isConnected).toBe(true);
});
