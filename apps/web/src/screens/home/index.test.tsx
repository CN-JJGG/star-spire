import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import HomeScreen from "./index";

/** 用 1600×900 的假视口把 Landing 挂起来：断言渲染没崩、菜单齐、home 页不显示右侧控制台。 */
describe("HomeScreen", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
  });

  it("1600×900：主菜单九行都在（中英双语），右侧控制台在 home 页隐藏", async () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      width: 1600,
      height: 900,
      x: 0,
      y: 0,
      top: 0,
      left: 0,
      right: 1600,
      bottom: 900,
      toJSON: () => ({}),
    } as DOMRect);
    const host = document.createElement("div");
    document.body.append(host);
    const root = createRoot(host);
    await act(async () => {
      root.render(
        <MemoryRouter>
          <HomeScreen />
        </MemoryRouter>,
      );
    });
    const text = host.textContent ?? "";
    for (const label of ["向新的星区进发", "开始冒险", "继续上一次的旅程", "Continue", "读取旅程", "更新日志", "语言", "制作", "设置", "在新标签页打开资料库", "Open wiki in a new tab", "退出"]) {
      expect(text).toContain(label);
    }
    // HomeMenu.cs:112 —— home 页 HomeConsole 是 Collapsed
    expect(text).not.toContain("返回主菜单");
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const wiki = Array.from(host.querySelectorAll("button")).find((button) =>
      button.textContent?.includes("在新标签页打开资料库"),
    );
    expect(wiki).toBeDefined();
    await act(async () => wiki?.click());
    expect(open).toHaveBeenCalledWith(new URL("/assets/wiki/index.html", window.location.href).href, "_blank", "noopener");
    await act(async () => root.unmount());
  });
});
