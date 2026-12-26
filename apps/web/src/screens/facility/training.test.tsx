import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { TrainingExtra, TrainingFrame, TrainingRow } from "../../protocol/frames";
import { Training } from "../../ui/commander/Training";

vi.mock("../../ui/OrbitPlanet", () => ({ OrbitPlanet: () => null }));
vi.mock("../../stage3d/CommanderModel", () => ({ CommanderModel: () => null, commanderModelStill: () => undefined }));
vi.mock("../../audio", () => ({ deck: { click: vi.fn() } }));

const skill: TrainingRow = {
  id: "skill", name: "跳击", description: "测试技能", icon: null, price: 4, level: 3,
  source: "new", category: "manual", status: "", token: "learn", owned: false,
};
const potion: TrainingExtra = {
  ...skill, id: "potion::combat_4", name: "蟑螂援军信标", description: "召唤援军", price: 1,
  source: "extra", category: "consumable", level: 0, quality: 2, token: "support",
};
const queen: TrainingExtra = {
  ...potion, id: "kh_queen::3", name: "虫母招募 · 克里莎", description: "招募虫母", price: 6,
  category: "queen", quality: 4, token: "recruit",
};
const shop: TrainingFrame = {
  rows: [skill], extras: [potion, queen], revision: 1, cycle: 1, spent: 0,
};
const host = document.createElement("div");
let root: ReturnType<typeof createRoot>;
const buy = vi.fn(async (_token: string) => {});
const show = (data = shop, busy = false) => act(() => {
  root.render(<Training shop={data} busy={busy} balance={9} buy={buy} />);
});
function button(name: string) {
  const hit = Array.from(host.querySelectorAll("button")).find(b => b.textContent?.includes(name));
  if (!hit) throw Error("Missing button " + name);
  return hit;
}
const click = (name: string) => act(() => button(name).click());

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  document.body.append(host);
  root = createRoot(host);
  buy.mockClear();
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

it("未下发虫群补给的商店保留原有技能和撤销，不显示预留能量", () => {
  show({ ...shop, extras: undefined, rows: [{ ...skill, owned: true, token: "", status: "已掌握", undo: "undo" }] });
  expect(host.textContent).not.toContain("虫群补给");
  expect(host.textContent).toContain("3 级");
  expect(host.textContent).not.toContain("预留能量");
  click("撤销本次整备购买");
  click("确认撤销");
  expect(buy).toHaveBeenCalledWith("undo");
});

it("点数补给独立于四项技能，切换商品需重新确认，重复提交无效", () => {
  show({ ...shop, rows: [1, 2, 3, 4].map(i => ({ ...skill, id: String(i) })) });
  expect(host.textContent).not.toContain("预留能量");
  expect(host.querySelectorAll(".ht-entry")).toHaveLength(6);
  click(potion.name);
  expect(host.textContent).toContain("放入支援栏");
  expect(host.textContent).not.toContain("0 级");
  click("兑换 · 1");
  click(queen.name);
  expect(host.textContent).toContain("虫母议会");
  click("兑换 · 6");
  expect(buy).not.toHaveBeenCalled();
  click("确认支出 6");
  click("兑换 · 6");
  expect(buy).toHaveBeenCalledExactlyOnceWith("recruit");
  show({ ...shop, revision: 2, extras: [potion, { ...queen, status: "已招募", token: "", owned: true }] });
  expect(host.querySelector<HTMLButtonElement>(".ht-side button")?.disabled).toBe(true);
  expect(host.textContent).toContain("已招募");
  click(potion.name);
  click("兑换 · 1");
  click("确认支出 1");
  expect(buy).toHaveBeenLastCalledWith("support");
});

it("虫母与消耗品共享四格，议会可定位第四项，购买后保留原位", () => {
  const last = { ...queen, id: "kh_queen::2", name: "尼雅德拉", token: "nidra" };
  const extras = [potion, queen, { ...potion, id: "potion::combat_5", name: "异龙援军" }, last];
  const rows = [1, 2, 3, 4].map(i => ({ ...skill, id: String(i) }));
  act(() => root.render(<Training shop={{ ...shop, rows, extras }} busy={false} balance={9}
    initialPick={last.id} buy={buy} />));
  expect(host.textContent).toContain("虫母与消耗品 · 每层最多 4 项");
  const names = () => Array.from(host.querySelectorAll(".ht-entry b"), b => b.textContent).slice(rows.length);
  expect(host.querySelectorAll(".ht-entry")).toHaveLength(8);
  expect(host.querySelector(".ht-side")?.textContent).toContain(last.name);
  const desired = extras.map(o => o.name);
  expect(names()).toEqual(desired);
  click("兑换 · 6");
  click("确认支出 6");
  expect(buy).toHaveBeenCalledExactlyOnceWith("nidra");
  show({ ...shop, rows, revision: 2, extras: [...extras.slice(0, 3), { ...last, owned: true, token: "", status: "已招募" }] });
  expect(names()).toEqual(desired);
  expect(host.querySelector<HTMLButtonElement>(".ht-side button")?.disabled).toBe(true);
  click(queen.name);
  expect(button("兑换 · 6").disabled).toBe(false);
});

it.each([potion, queen])("四格全部为 $category 时可独立选择和兑换", offer => {
  const extras = [1, 2, 3, 4].map(i => ({ ...offer, id: offer.id + i, name: offer.name + i, token: "buy" + i }));
  show({ ...shop, rows: [], extras });
  expect(host.querySelectorAll(".ht-entry")).toHaveLength(4);
  click(extras[3].name);
  click("兑换 · " + offer.price);
  click("确认支出 " + offer.price);
  expect(buy).toHaveBeenCalledExactlyOnceWith("buy4");
});

it("无商品时仅显示缺货说明，不保留空的详情面板", () => {
  show({ ...shop, rows: [], extras: [] });
  expect(host.textContent).toContain("当前没有可供学习的技能");
  expect(host.querySelector(".ht-side")).toBeNull();
});

it("技能售罄时仍可查看支援栏已满、点数不足和当层已购，战斗中不能兑换", () => {
  for (const status of ["支援栏已满", "点数不足", "本层已购"]) {
    show({ ...shop, rows: [], extras: [{ ...potion, token: "", status }] });
    const action = host.querySelector<HTMLButtonElement>(".ht-side button");
    expect(action?.disabled).toBe(true);
    expect(action?.textContent).toBe(status);
  }
  show({ ...shop, rows: [] }, true);
  expect(button("兑换 · 1").disabled).toBe(true);
  expect(buy).not.toHaveBeenCalled();
});
