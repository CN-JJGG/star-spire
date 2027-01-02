import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { LeviathanFrame } from "../../protocol/leviathan";
import { overlay } from "../../ui/overlay";
import { LeviathanFacility } from "./leviathan";

vi.mock("../../ui/OrbitPlanet", () => ({ OrbitPlanet: () => null }));
vi.mock("../../stage3d/CommanderModel", () => ({ CommanderModel: () => null, commanderModelStill: () => undefined }));
vi.mock("../../audio", () => ({ deck: { click: vi.fn() } }));

const icon = "btn-unit-zerg-queen.png";
const fixture: LeviathanFrame = {
  level: 61, power: 80, title: "虫群主宰", threat: "斩首行动", next: "全面战争",
  points: 4, slots: 4, reset: true, ultimateLimit: 2, revision: 11, will: 1, hasSeal: true,
  queens: [{ id: "5", name: "瑞罗斯", desc: "", enhanced: "", ultimate: "", active: true,
    unlocked: true, onSale: false, quality: "传说", price: 400,
    upgraded: true, marked: false, icon }],
  talents: [{ id: "1", name: "骨刃强化", desc: "", icon, branch: 0, tier: 0, rank: 1, max: 3,
    requires: 0, canLearn: true, canUndo: true }],
  forms: [{ id: "2", name: "灵能刀锋女王", desc: "", icon, active: false, available: true, requirement: "" }],
  genes: [], bonuses: [], planets: [],
  pending: [{ id: "77", name: "测试星球", kind: "工业星球",
    options: [{id: "eat", name: "吞噬星球", desc: ""}, { id: "hold", name: "占领星球", desc: "" }],
    genes: [{id: "4", name: "过度繁殖", desc: ""}] }],
};

const host = document.createElement("div");
let root: ReturnType<typeof createRoot>;
const send = vi.fn();
const openEvolution = vi.fn();
const show = (running = false, data = fixture) => {
  act(() => root.render(<LeviathanFacility data={data} running={running} send={send} onOpenEvolution={openEvolution}/>));
};
const button = (label: string) => {
  const hit = Array.from(host.querySelectorAll("button")).find(e => e.textContent?.includes(label));
  if (!hit) throw Error("Missing button " + label);
  return hit;
};
const click = (label: string) => act(() => button(label).click());
const submitDialog = (label: string) => {
  const entry = overlay.getSnapshot().stack.at(-1)!;
  act(() => root.render(<>{entry.render({ close: () => overlay.close(entry.id) })}</>));
  click(label);
};

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  document.body.append(host);
  root = createRoot(host);
  send.mockClear();
  openEvolution.mockClear();
});
afterEach(() => {
  act(() => root.unmount());
  overlay.closeTop();
  host.remove();
  vi.unstubAllGlobals();
});

it("低霸权时，万虫之母或印记可开启已任命虫母的强化，印记同时开启终极", () => {
  const low = { ...fixture, power: 20, pending: [] };
  show(false, low);
  expect(host.querySelector(".lv-member")?.textContent).toContain("基础能力");
  show(false, { ...low, talents: [{ ...fixture.talents[0], id: "36" }] });
  expect(host.querySelector(".lv-member")?.textContent).toContain("强化能力");
  click("虫母议会");
  expect(host.querySelectorAll('.lv-perk[data-live="true"]')).toHaveLength(1);
  show(false, { ...low, queens: [{ ...fixture.queens[0], upgraded: false, marked: true }] });
  expect(host.querySelectorAll('.lv-perk[data-live="true"]')).toHaveLength(2);
  expect(button("天空领主").disabled).toBe(false);
  expect(host.textContent).not.toContain("需 75 霸权");
  show(false, { ...low, queens: [{ ...fixture.queens[0], upgraded: false, marked: true, active: false }] });
  expect(host.querySelectorAll('.lv-perk[data-live="true"]')).toHaveLength(0);
  expect(host.querySelector('[aria-label="固定意志"]')).toBeNull();
});

it("未解锁的虫母不可任免、进化或启用意志，上架时只能跳转进化腔", () => {
  const starter = { ...fixture.queens[0], id: "1", name: "扎加拉", quality: "", price: 0, upgraded: false };
  const locked = { ...fixture.queens[0], unlocked: false, onSale: true };
  const data = { ...fixture, pending: [], queens: [starter, locked] };
  show(false, data);
  expect(host.querySelectorAll(".lv-member")).toHaveLength(1);
  click("虫母议会");
  expect(host.textContent).toContain("已解锁 1 / 2");
  expect(host.textContent).toContain("扎加拉初始解锁");
  expect(host.querySelector(".lv-wills")).toBeNull();
  const queen = host.querySelectorAll(".lv-queen")[1];
  expect(queen.textContent).toContain("传说");
  expect(queen.textContent).toContain("未解锁");
  expect(queen.textContent).toContain("400");
  expect(queen.querySelectorAll("button")).toHaveLength(1);
  expect(queen.querySelectorAll('[data-live="true"]')).toHaveLength(0);
  click("前往进化腔");
  show(true, data);
  expect(button("前往进化腔").disabled).toBe(true);
  click("前往进化腔");
  expect(openEvolution).toHaveBeenCalledExactlyOnceWith("5");
  show(false, { ...data, queens: [starter, { ...locked, onSale: false }] });
  expect(queen.textContent).toContain("本层未上架");
  expect(queen.querySelectorAll("button")).toHaveLength(0);
  show(false, { ...data, queens: [starter, { ...locked, onSale: false, unlocked: true, active: false }] });
  expect(queen.querySelector('[aria-label="任命瑞罗斯"]')).not.toBeNull();
  expect(send).not.toHaveBeenCalled();
});

it("已进化时禁用印记，印记激活时仅能撤回，撤回后可改为永久进化", () => {
  show();
  click("虫母议会");
  expect(button("指定印记").disabled).toBe(true);
  const marked = { ...fixture.queens[0], marked: true, upgraded: false };
  show(true, { ...fixture, queens: [marked] });
  expect(button("撤回印记").disabled).toBe(true);
  show(false, { ...fixture, queens: [marked] });
  expect(host.textContent).toContain("印记已激活终极能力");
  expect(host.textContent).not.toContain("进化 · 2 点");
  click("撤回印记");
  expect(send).toHaveBeenCalledExactlyOnceWith({ action: "facility_buy", token: "kerrigan:11:seal:5" });
  show(false, { ...fixture, queens: [{ ...marked, marked: false }] });
  expect(button("进化 · 2 点").disabled).toBe(false);
});

it("议会八个定位与首次生效条件跟随虫母编号，旧数据缺失时不显示时间", () => {
  const queens = Array.from({ length: 8 }, (_, i) => ({ ...fixture.queens[0], id: String(i + 1),
    first: [undefined, "开局", "孵化后", "43 秒", "开局", "15 秒", "24 秒", "敌军阵亡时"][i],
    active: i === 4 }));
  show(false, { ...fixture, queens: queens.reverse() });
  click("虫母议会");
  const roles = Array.from(host.querySelectorAll(".lv-queen-meta .ck-chip"), el => el.textContent);
  expect(roles).toEqual(["战场孵化", "资源补给", "坑道突袭", "全军强化", "空中突袭", "利维坦", "主巢卫队", "自爆虫潮"]);
  expect(host.querySelectorAll(".lv-queen-meta strong")).toHaveLength(7);
  expect(host.querySelectorAll(".lv-queen-meta")[4].textContent).toContain("首次生效 43 秒");
  expect(host.textContent).toContain("主基地就绪后");
  expect(host.textContent).toContain("后续周期为基础值");
  expect(host.textContent).toContain("临时战斗援军最多存活 75 秒");
});

it("满席时允许撤下，空席时允许任命，只有在任且有足够霸权与点数时才能确认进化", () => {
  const current = { ...fixture.queens[0], upgraded: false };
  const bench = { ...current, id: "2", name: "尼雅德拉", active: false };
  const data = { ...fixture, slots: 1, queens: [current, bench] };
  show(false, data);
  click("虫母议会");
  expect(button("席位已满").disabled).toBe(true);
  expect(host.querySelector<HTMLButtonElement>('[aria-label="尼雅德拉指定印记"]')?.disabled).toBe(true);
  click("撤下");
  show(false, { ...data, revision: 12, queens: [{ ...current, active: false }, bench] });
  act(() => host.querySelector<HTMLButtonElement>('[aria-label="任命尼雅德拉"]')!.click());
  const switched = { ...data, revision: 13, queens: [{ ...bench, active: true }] };
  show(false, { ...switched, points: 1 });
  expect(button("进化 · 2 点").disabled).toBe(true);
  show(false, { ...switched, power: 74 });
  expect(button("进化 · 2 点").disabled).toBe(true);
  show(false, { ...switched, power: 75, points: 2 });
  click("进化 · 2 点");
  expect(send).toHaveBeenCalledTimes(2);
  submitDialog("进化");
  expect(send.mock.calls.map(([a]) => a.token)).toEqual(["kerrigan:11:queen:5", "kerrigan:12:queen:2", "kerrigan:13:upgrade:2"]);
});

it("吞噬前必须选基因，确认前不提交，处置和基因用同一报价版本", () => {
  show();
  click("吞噬星球");
  expect(host.querySelector<HTMLButtonElement>(".lv-actions button")!.disabled).toBe(true);
  click("过度繁殖");
  act(() => host.querySelector<HTMLButtonElement>(".lv-actions button")!.click());
  expect(send).not.toHaveBeenCalled();
  submitDialog("确认处置");
  expect(send).toHaveBeenCalledExactlyOnceWith({ action: "facility_buy", token: "kerrigan:11:planet:77.eat.4" });
});

it("切换到占领不会携带此前选中的基因", () => {
  show();
  click("吞噬星球");
  click("过度繁殖");
  click("占领星球");
  act(() => host.querySelector<HTMLButtonElement>(".lv-actions button")!.click());
  submitDialog("确认处置");
  expect(send).toHaveBeenCalledExactlyOnceWith({ action: "facility_buy", token: "kerrigan:11:planet:77.hold.0" });
});

it("虫母议会显示点数上架状态，双渠道共存，招募后不再显示购买入口", () => {
  const points = { id: "5", price: 6, open: vi.fn() };
  const render = (onSale: boolean, unlocked = false) => {
    const queen = { ...fixture.queens[0], active: false, unlocked, onSale };
    act(() => root.render(<LeviathanFacility data={{ ...fixture, queens: [queen] }} running={false}
      send={send} onOpenEvolution={openEvolution} pointQueens={[points]} />));
  };
  render(false);
  click("虫母议会");
  expect(host.textContent).not.toContain("本层未上架");
  click("点数商店 · 6 点");
  expect(points.open).toHaveBeenCalledOnce();
  expect(send).not.toHaveBeenCalled();
  render(true);
  expect(button("前往进化腔").disabled).toBe(false);
  expect(button("点数商店 · 6 点").disabled).toBe(false);
  render(false, true);
  expect(host.querySelector(".lv-queen-purchase")).toBeNull();
  expect(button("任命").disabled).toBe(false);
});

it("同时上架多位虫母时，议会的点数入口各自跳到对应商品", () => {
  const first = { ...fixture.queens[0], active: false, unlocked: false };
  const second = { ...first, id: "2", name: "尼雅德拉" };
  const points = [second, first].map(q => ({ id: q.id, price: 4, open: vi.fn() }));
  act(() => root.render(<LeviathanFacility data={{ ...fixture, queens: [first, second] }} running={false}
    send={send} pointQueens={points} />));
  click("虫母议会");
  expect(host.querySelectorAll(".lv-queen-purchase button")).toHaveLength(2);
  act(() => host.querySelector<HTMLButtonElement>('[aria-label="瑞罗斯本层在售，前往点数商店"]')!.click());
  expect(points[1].open).toHaveBeenCalledOnce();
  expect(points[0].open).not.toHaveBeenCalled();
  act(() => host.querySelector<HTMLButtonElement>('[aria-label="尼雅德拉本层在售，前往点数商店"]')!.click());
  expect(points[0].open).toHaveBeenCalledOnce();
  expect(send).not.toHaveBeenCalled();
});

it("天赋左右键跟随后端权限和版本，战斗过程中禁止修改", () => {
  show();
  click("异变进化");
  click("骨刃强化");
  const undo = () => act(() => { button("骨刃强化").dispatchEvent(new MouseEvent("contextmenu",{bubbles:true})); });
  show(false, { ...fixture, revision: 12 });
  undo();
  expect(send.mock.calls.map(([a]) => a.token)).toEqual(["kerrigan:11:talent:1", "kerrigan:12:undo:1"]);
  show(true);
  click("骨刃强化");
  undo();
  click("虫母议会");
  click("撤下");
  click("天空领主");
  expect(send).toHaveBeenCalledTimes(2);
});

it("印记、意志和最终形态沿用设施协议，最终进化要求二次确认", () => {
  const queen = { ...fixture.queens[0], upgraded: false };
  show(false, { ...fixture, queens: [queen] });
  click("虫母议会");
  click("指定印记");
  show(false, { ...fixture, revision: 12, queens: [{ ...queen, marked: true }] });
  click("天空领主");
  click("最终进化");
  click("选择形态");
  expect(send).toHaveBeenCalledTimes(2);
  submitDialog("确认进化");
  expect(send.mock.calls.map(([a]) => a.token)).toEqual(["kerrigan:11:seal:5", "kerrigan:12:will:3", "kerrigan:12:form:2"]);
});

const infected = (full: boolean): LeviathanFrame => ({
  ...fixture,
  army: Array.from({length: full ? 20 : 1}, (_, i) => ({id: String(i+1), name: "感染步兵队", desc: "陆战队员 ×5"})),
  pending: [{...fixture.pending[0], options: [...fixture.pending[0].options, {id:"infect",name:"感染星球",desc:""}],
    squads: [{id:"2",name:"感染突击队",desc:"平民"}, {id:"7",name:"感染攻城队",desc:"攻城坦克"}]}]
});
it.each([[false, "7"], [true, "7-20"], [true, "0"]] as const)("感染小队满编 %s 时只提交确认后的编制 %s", (full, arg) => {
  show(false, infected(full));
  click("感染星球");
  const submit = host.querySelector<HTMLButtonElement>(".lv-actions button")!;
  expect(submit.disabled).toBe(true);
  click("感染攻城队");
  expect(submit.disabled).toBe(full);
  if (full) click(arg === "0" ? "保留原编制" : "20 · 感染步兵队");
  act(() => submit.click());
  expect(send).not.toHaveBeenCalled();
  submitDialog("确认处置");
  expect(send).toHaveBeenCalledExactlyOnceWith({ action: "facility_buy", token: "kerrigan:11:planet:77.infect." + arg });
});
it.each([
  [1, 5, "每90秒派出全部1队"], [2, 10, "每90秒派出全部2队"], [3, 10, "交替派出1队和2队"],
  [5, 15, "交替派出2队和3队"], [6, 15, "每60秒派出3队"], [10, 20, "每60秒派出4队"],
  [15, 25, "每60秒派出5队"], [20, 30, "每45秒派出6队"],
] as const)("军团 %i 队时每批最多 %i 人口", (size, limit, timing) => {
  const data = infected(true);
  show(false, {...data, army: data.army!.slice(0, size)});
  expect(host.textContent).toContain("循环出击");
  expect(host.textContent).toContain("（" + limit + "人口）");
  expect(host.textContent).toContain(timing);
});

it("每位虫母单独按兵种收费，全部中阶完成后才开放高阶，战斗和余额不足时禁止购买", () => {
  const mid = { id: "14", rank: 1, live: 1, eligible: true, available: true, credits: 400, points: 3 };
  const base = { id: "15", rank: 0, live: 0, eligible: true, available: true, credits: 300, points: 2 };
  const data: LeviathanFrame = { ...fixture, pending: [], wallet: 400, evolution: 6,
    doctrineCosts:[[300,2],[400,3]],
    doctrines: Array.from({length:5}, () => ["瑞罗斯","","","","变化","效果"]),
    specialties:[["5","雷兽","基础","基本效果","强化","进阶效果","终极","高阶效果"],
      ["5","幼雷兽","基础","基本效果","强化","进阶效果","终极","高阶效果"]],
    queens: [{ ...fixture.queens[0], doctrine: [{ ...mid, eligible:false, available:false },base] }] };
  show(false, data);
  click("虫母议会");
  expect(host.textContent).toContain("生命 +20%");
  expect(host.textContent).toContain("进化点 6");
  expect(host.textContent).toContain("300 军费 + 2 异变点");
  expect(host.textContent).toContain("400 军费 + 3 进化点");
  expect(host.textContent).toContain("中阶 1/2");
  expect(host.querySelectorAll('.lv-study-path [data-state=live]')).toHaveLength(3);
  expect(button("需全部中阶").disabled).toBe(true);
  expect(button("需全部中阶").closest(".lv-study-unit")?.textContent).toContain("400 军费 + 3 进化点");
  expect(button("研发中阶").closest(".lv-study-unit")?.textContent).toContain("300 军费 + 2 异变点");
  expect(button("研发中阶").disabled).toBe(false);
  show(true, data);
  expect(button("研发中阶").disabled).toBe(true);
  const full={...data,queens:[{ ...fixture.queens[0], doctrine:[mid,{...mid,id:"15"}] }]};
  show(false, { ...full, evolution: 1, queens: [{ ...fixture.queens[0],
    doctrine: full.queens[0].doctrine.map(row=>({...row,available:false})) }] });
  expect(button("进化点不足").disabled).toBe(true);
  expect(button("进化点不足").closest(".lv-study-unit")?.textContent).toContain("400 军费 + 3 进化点");
  show(false, full);
  expect(host.textContent).toContain("中阶 2/2");
  click("研发高阶");
  submitDialog("确认研发");
  expect(send).toHaveBeenCalledExactlyOnceWith({action:"facility_buy",token:"kerrigan:11:specialty:14"});
});

it("从感染切换到占领不携带队伍编号", () => {
  show(false, infected(false));
  click("感染星球");
  click("感染突击队");
  click("占领星球");
  act(() => host.querySelector<HTMLButtonElement>(".lv-actions button")!.click());
  submitDialog("确认处置");
  expect(send).toHaveBeenCalledExactlyOnceWith({action:"facility_buy",token:"kerrigan:11:planet:77.hold.0"});
});
