import { readFileSync } from "node:fs";
import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "../../fixtures/json/01-route.json";
import type { RouteFrame, ShopFrame } from "../../protocol/frames";
import { frames } from "../../session/store";
import { RaceDock } from "../route/Hud";
import ShopScreen from "./index";
import "../../styles/offer-item.css";

const send = vi.hoisted(() => vi.fn());
vi.mock("../../session/client", () => {
  const session = { send, status: "live" };
  return { useSession: () => session };
});

const quote = (seq: number, credits: number, rows: ShopFrame["rows"] = []): ShopFrame => ({
  event: "shop", seq, credits, commander: "raynor", creditFloor: 0,
  running: false, rows, refreshPrice: 100, refreshToken: "refresh-" + seq,
  removePrice: 200, removeOptions: [], discardOptions: [], canRefresh: true, developerShop: false,
});

function TestRoutes() {
  const navigate = useNavigate();
  return (
    <Routes>
      <Route path="/route" element={
        <RaceDock frame={fixture as unknown as RouteFrame} onNavigate={(screen) => navigate("/" + screen)} />
      } />
      <Route path="/shop" element={<><ShopScreen /><button onClick={() => navigate("/route")}>返回星图</button></>} />
    </Routes>
  );
}

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  send.mockClear();
  frames.reset();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  frames.reset();
  vi.unstubAllGlobals();
});

function mount(entry: string) {
  act(() => root.render(<StrictMode><MemoryRouter initialEntries={[entry]}><TestRoutes /></MemoryRouter></StrictMode>));
}

function click(label: string) {
  const button = [...host.querySelectorAll("button")].find((el) => el.textContent?.includes(label));
  expect(button).toBeDefined();
  act(() => button!.click());
}

describe("打开商店", () => {
  it("从底栏进入只发一次请求，重新进入等待新报价", () => {
    frames.setConnected(true);
    mount("/route");
    click("商店");
    expect(send.mock.calls).toEqual([[{ action: "shop" }]]);
    expect(host.textContent).toContain("正在读取商店商品");
    act(() => frames.push(quote(1, 1234)));
    expect(host.textContent).toContain("1234 军费");

    click("返回星图");
    click("商店");
    expect(send.mock.calls).toEqual([[{ action: "shop" }], [{ action: "shop" }]]);
    expect(host.textContent).not.toContain("1234 军费");
    act(() => frames.push(quote(2, 5678)));
    expect(host.textContent).toContain("5678 军费");
  });

  it("直接打开商店链接时等会话连接，再请求一次", () => {
    mount("/shop");
    expect(send).not.toHaveBeenCalled();
    act(() => frames.setConnected(true));
    expect(send.mock.calls).toEqual([[{ action: "shop" }]]);
  });

  it("只对本轮买过且不可再买的报价显示已购买", () => {
    frames.setConnected(true);
    mount("/shop");
    const row: ShopFrame["rows"][number] = {
      itemId: "Armor", name: "步兵护甲", group: "步兵", category: "technology", price: 100,
      locked: false, lockUsed: false, canLock: true, eligible: true, bought: false,
      description: "提高护甲。", token: "buy", quality: 1, icon: null,
    };
    const status = () => host.querySelector(".ck-price-status")?.textContent;
    const disabled = () => host.querySelector<HTMLButtonElement>(".ck-offer-btn")?.disabled;

    act(() => frames.push(quote(1, 500, [row])));
    expect(status()).toBe("购买");
    expect(disabled()).toBe(false);
    act(() => frames.push(quote(2, 500, [{ ...row, eligible: false }])));
    expect(status()).toBe("不可购买");
    expect(disabled()).toBe(true);
    act(() => frames.push(quote(3, 400, [{ ...row, eligible: false, bought: true }])));
    expect(status()).toBe("已购买");
    expect(disabled()).toBe(true);
    act(() => frames.push(quote(4, 400, [{ ...row, bought: true }])));
    expect(status()).toBe("购买");
    expect(disabled()).toBe(false);
  });

  it("可购买主按钮和不可购买次按钮的标签、金额都继承各自按钮主题前景色", async () => {
    frames.setConnected(true);
    mount("/shop");
    const rows = [
      { itemId: "Marine", name: "可购买商品", group: "步兵", category: "technology" as const, price: 100,
        locked: false, lockUsed: false, canLock: true, eligible: true, bought: false,
        description: "可购买商品描述。", token: "buy", quality: 1, icon: null },
      { itemId: "Firebat", name: "不可购买商品", group: "步兵", category: "technology" as const, price: 100,
        locked: false, lockUsed: false, canLock: true, eligible: false, bought: false,
        description: "不可购买商品描述。", token: "disabled", quality: 1, icon: null },
    ];
    act(() => frames.push(quote(1, 500, rows)));

    const buyButton = [...host.querySelectorAll<HTMLButtonElement>(".ck-offer-btn")]
      .find((button) => button.querySelector(".ck-price-status")?.textContent === "购买");
    const disabledButton = [...host.querySelectorAll<HTMLButtonElement>(".ck-offer-btn")]
      .find((button) => button.querySelector(".ck-price-status")?.textContent === "不可购买");
    expect(buyButton).toBeDefined();
    expect(disabledButton).toBeDefined();
    expect(disabledButton!.disabled).toBe(true);

    // jsdom 不执行 CSS 层叠；验证源码中的同一颜色规则覆盖标签和金额。
    const offerStyles = readFileSync("src/styles/offer-item.css", "utf8");
    expect(offerStyles).toMatch(/\.ck-mono \.ck-offer-btn\.mh-button \.ck-price-status,\s*\.ck-mono \.ck-offer-btn\.mh-button \.ck-price\s*\{\s*color:\s*inherit;/);
    expect(buyButton!.querySelector(".ck-price-status")?.textContent).toBe("购买");
    expect(buyButton!.querySelector(".ck-price")).not.toBeNull();
    expect(disabledButton!.querySelector(".ck-price-status")?.textContent).toBe("不可购买");
    expect(disabledButton!.querySelector(".ck-price")).not.toBeNull();
  });
});
