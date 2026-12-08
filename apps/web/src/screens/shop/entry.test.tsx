import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "../../fixtures/json/01-route.json";
import type { RouteFrame, ShopFrame } from "../../protocol/frames";
import { frames } from "../../session/store";
import { RaceDock } from "../route/Hud";
import ShopScreen from "./index";

const send = vi.hoisted(() => vi.fn());
vi.mock("../../session/client", () => {
  const session = { send, status: "live" };
  return { useSession: () => session };
});

const quote = (seq: number, credits: number): ShopFrame => ({
  event: "shop", seq, credits, commander: "raynor", creditFloor: 0,
  running: false, rows: [], refreshPrice: 100, refreshToken: "refresh-" + seq,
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
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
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
});
