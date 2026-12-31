import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { RaynorFacilityFrame } from "../../protocol/frames";
import type { BountyBoard, BountyRow } from "./types";
import { RaynorFacility } from "./raynor";

vi.mock("../../stage3d/CommanderModel", () => ({ CommanderModel: () => null, commanderModelStill: () => undefined }));
vi.mock("../../audio", () => ({ deck: { click: vi.fn() } }));

/** 一条悬赏（slay_raynor_bounty.py:156-170 _make_bounty 的界面字段）；不给 portrait 就不挂联系人肖像 */
const row = (id: string, overrides: Partial<BountyRow> = {}): BountyRow => ({
  id,
  tier: 2,
  contact: "雷诺",
  trust: 4,
  title: "清扫行动（60单位）",
  description: "在下一场战斗中击杀 60 个敌方单位。",
  reward: { kind: "credits", label: "+160 军费", credits: 160 },
  penalty: 80,
  cancel_fee: 30,
  penalties_paid: 0,
  ...overrides,
});

const board: BountyBoard = {
  maxActive: 2,
  refreshCost: 100,
  canRefresh: true,
  active: [row("a:1")],
  board: [row("b:1"), row("b:2")],
  history: [],
};

/** running 就是 facility.py:104-114 的 running：正在启动 或 本关已开战（session.py:546/566） */
const frame = (running: boolean, patch: Partial<BountyBoard> = {}): RaynorFacilityFrame => ({
  event: "facility",
  seq: 1,
  commander: "raynor",
  credits: 1840,
  creditFloor: 0,
  running,
  permissions: [],
  offers: [],
  bounty: { ...board, ...patch } as unknown as RaynorFacilityFrame["bounty"],
});

const host = document.createElement("div");
let root: ReturnType<typeof createRoot>;
const send = vi.fn();
const show = (running: boolean, patch: Partial<BountyBoard> = {}) => {
  act(() =>
    root.render(
      <RaynorFacility
        frame={frame(running, patch)}
        running={running}
        send={send}
        tabs={{ bounty: true }}
        onTabs={() => {}}
        panel="bounty"
      />,
    ),
  );
};
const button = (label: string) => {
  const hit = Array.from(host.querySelectorAll("button")).find((el) => el.textContent?.includes(label));
  if (!hit) throw Error("Missing button " + label);
  return hit;
};
const click = (label: string) => act(() => button(label).click());

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  document.body.append(host);
  root = createRoot(host);
  send.mockClear();
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

it("running 时悬赏栏说明锁定原因与解锁条件，接取 / 取消 / 刷新都禁用并带同一句 title", () => {
  show(true);
  const lock = host.querySelector(".ry-lock");
  expect(lock?.textContent).toContain("本关已开始或正在启动");
  expect(lock?.textContent).toContain("完成本关并进入下一层后可继续接取、取消与刷新悬赏");

  const accept = button("接取悬赏");
  expect(accept.disabled).toBe(true);
  expect(accept.title).toBe("本关已开始或正在启动，无法接取悬赏；完成本关并进入下一层后恢复");

  const cancel = button("支付退约金");
  expect(cancel.disabled).toBe(true);
  expect(cancel.title).toBe("本关已开始或正在启动，无法取消悬赏；完成本关并进入下一层后恢复");

  const refresh = button("刷新榜单");
  expect(refresh.disabled).toBe(true);
  expect(refresh.title).toBe("本关已开始或正在启动，无法刷新榜单；完成本关并进入下一层后恢复");
  expect(refresh.title).not.toContain("军费不足");

  click("接取悬赏");
  click("支付退约金");
  click("刷新榜单");
  expect(send).not.toHaveBeenCalled();
});

it("非 running 时不显示锁定说明，接取 / 取消 / 刷新恢复可用且不带锁定 title", () => {
  show(false);
  expect(host.querySelector(".ry-lock")).toBeNull();

  const accept = button("接取悬赏");
  expect(accept.disabled).toBe(false);
  expect(accept.title).toBe("");
  const cancel = button("支付退约金");
  expect(cancel.disabled).toBe(false);
  expect(cancel.title).toBe("");
  const refresh = button("刷新榜单");
  expect(refresh.disabled).toBe(false);
  expect(refresh.title).toBe("");

  click("接取悬赏");
  click("支付退约金");
  click("刷新榜单");
  expect(send.mock.calls.map(([action]) => action)).toEqual([
    { action: "bounty_accept", id: "b:1" },
    { action: "bounty_cancel", id: "a:1" },
    { action: "bounty_refresh" },
  ]);
});

it("悬赏栏已满与军费不足各有自己的 title，running 时锁定原因优先", () => {
  show(false, { active: [row("a:1"), row("a:2")] });
  const full = button("悬赏栏已满");
  expect(full.disabled).toBe(true);
  expect(full.title).toBe("悬赏栏已满");

  show(false, { canRefresh: false });
  const poor = button("刷新榜单");
  expect(poor.disabled).toBe(true);
  expect(poor.title).toBe("军费不足，无法刷新榜单");

  show(true, { active: [row("a:1"), row("a:2")], canRefresh: false });
  expect(button("悬赏栏已满").title).toBe("本关已开始或正在启动，无法接取悬赏；完成本关并进入下一层后恢复");
  expect(button("刷新榜单").title).toBe("本关已开始或正在启动，无法刷新榜单；完成本关并进入下一层后恢复");
});
