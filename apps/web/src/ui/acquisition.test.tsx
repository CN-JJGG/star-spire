// @vitest-environment jsdom
import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { AcquisitionModal, type AcquiredItem } from "./acquisition";
import { overlay } from "./overlay";

beforeAll(() => {
  (globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  while (overlay.size) overlay.closeTop();
});

const item = (id: string, name = id, extra: Partial<AcquiredItem> = {}): AcquiredItem => ({
  id,
  kind: "item",
  name,
  ...extra,
});

const pressEscape = () =>
  act(() => {
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true }));
  });

describe("AcquisitionModal", () => {
  it("一屏列完同批条目：名称、类别、份数与来源都在卡片上", () => {
    const entries = [
      item("tech-1", "步兵武器等级 2", { kind: "tech", description: "远程武器伤害提高 1 点。", count: 2, source: "银炉" }),
      item("relic-1", "玉护符", { kind: "relic", source: "巨型胶囊" }),
    ];
    act(() => root.render(<AcquisitionModal entries={entries} meta="银炉" hint="已计入本次旅程" />));

    const cards = host.querySelectorAll(".ss-acq-card");
    expect(cards).toHaveLength(2);
    expect(cards[0].querySelector(".ss-acq-card__kicker")?.textContent).toContain("新科技");
    expect(cards[0].querySelector(".ss-acq-card__name")?.textContent).toBe("步兵武器等级 2");
    expect(cards[0].querySelector(".ss-acq-card__description")?.textContent).toBe("远程武器伤害提高 1 点。");
    expect(cards[0].querySelector(".ss-acq-card__count")?.textContent).toBe("×2");
    expect(cards[0].querySelector(".ss-acq-card__source")?.textContent).toContain("银炉");
    // 份数为 1 时不显示 ×N。
    expect(cards[1].querySelector(".ss-acq-card__count")).toBeNull();
    expect(host.querySelector(".ss-acq-head__meta")?.textContent).toBe("银炉");
    expect(host.querySelector(".ss-acq-foot__hint")?.textContent).toBe("已计入本次旅程");
  });

  it("同一批里同 id 的多条都能渲染，不撞 key", () => {
    const errors = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      const entries = [item("same", "同名卡"), item("same", "同名卡")];
      act(() => root.render(<StrictMode><AcquisitionModal entries={entries} /></StrictMode>));
      expect(host.querySelectorAll(".ss-acq-card")).toHaveLength(2);
      expect(errors).not.toHaveBeenCalled();
    } finally {
      errors.mockRestore();
    }
  });

  it("没有条目时给空态而不是空网格", () => {
    act(() => root.render(<AcquisitionModal entries={[]} />));
    expect(host.querySelector(".ss-acq-empty")?.textContent).toContain("本次没有获得新的物品");
    expect(host.querySelector(".ss-acq-grid")).toBeNull();
  });

  it("浮窗开着时 Esc 只关浮窗，不同时确认获取弹窗；第二下才收下", () => {
    const onConfirm = vi.fn();
    act(() => root.render(<AcquisitionModal entries={[item("a", "玉护符")]} onConfirm={onConfirm} />));
    act(() => {
      overlay.push({ title: "提示", render: () => <div>提示</div> });
    });

    const first = new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true });
    act(() => {
      document.body.dispatchEvent(first);
    });
    expect(overlay.size).toBe(0);
    expect(onConfirm).not.toHaveBeenCalled();
    expect(first.defaultPrevented).toBe(true);

    pressEscape();
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("吃掉 Esc 后停掉传播：window 上冒泡阶段的 Esc（菜单 / 事件选项）不跟着响应", () => {
    const onConfirm = vi.fn();
    const bubble = vi.fn();
    window.addEventListener("keydown", bubble);
    try {
      act(() => root.render(<AcquisitionModal entries={[item("a", "玉护符")]} onConfirm={onConfirm} />));
      const event = new KeyboardEvent("keydown", { key: "Escape", cancelable: true, bubbles: true });
      act(() => {
        document.body.dispatchEvent(event);
      });
      expect(onConfirm).toHaveBeenCalledTimes(1);
      expect(event.defaultPrevented).toBe(true);
      expect(bubble).not.toHaveBeenCalled();
    } finally {
      window.removeEventListener("keydown", bubble);
    }
  });
});
