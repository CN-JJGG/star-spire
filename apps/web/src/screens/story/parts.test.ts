import { describe, expect, it } from "vitest";
import { digitOf } from "./parts";
import { field, parseScene } from "./scene";

// Encounter.cs:82-111 的 token 规则；这里守的是解析本身，不是像素。
describe("parseScene", () => {
  it("拆出颜色与链接，并去掉 [u] 标记", () => {
    const runs = parseScene("[u][color=94D8B6][ref=item:relic::tea]茶叶[/ref][/color][/u] 与 [color=EF8580]血迹[/color]");
    expect(runs).toEqual([
      { text: "茶叶", color: "#94D8B6", shake: false, ref: "item:relic::tea" },
      { text: " 与 ", color: undefined, shake: false, ref: undefined },
      { text: "血迹", color: "#EF8580", shake: false, ref: undefined },
    ]);
  });

  it("shake 只在 [shake] 区间内生效，并还原 &bl; / &br; / &amp;", () => {
    const runs = parseScene("[shake]砰咚 &bl;1&br;[/shake] &amp;");
    expect(runs).toEqual([
      { text: "砰咚 [1]", color: undefined, shake: true, ref: undefined },
      { text: " &", color: undefined, shake: false, ref: undefined },
    ]);
  });

  it("8 位颜色按 WPF 的 AARRGGBB 换成 CSS 的 RRGGBBAA", () => {
    expect(parseScene("[color=80FF0000]x[/color]")[0].color).toBe("#FF000080");
  });

  it("没有标记时原样透传换行", () => {
    expect(parseScene("第一行\n第二行")).toEqual([
      { text: "第一行\n第二行", color: undefined, shake: false, ref: undefined },
    ]);
  });
});

// Encounter.cs:184-186 —— 数字键取的是第 n 个按钮，不是「第 n 个可用按钮」。
describe("digitOf", () => {
  it("1..9 给位置，其余一律 -1", () => {
    expect([1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => digitOf(String(n)))).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8]);
    expect(digitOf("0")).toBe(-1);
    expect(digitOf("a")).toBe(-1);
    expect(digitOf("Escape")).toBe(-1);
    expect(digitOf("10")).toBe(-1);
  });

  it("按下标取选项时，前面的不可用项仍占位（按 2 选到第 2 张卡）", () => {
    const options = [{ id: "a", available: false }, { id: "b", available: true }];
    expect(options[digitOf("1")].id).toBe("a"); // 不可用 → 界面上什么都不发生
    expect(options[digitOf("2")].id).toBe("b");
  });
});

describe("field", () => {
  it("对象取 zhCN，空则 enUS；数字转字符串", () => {
    expect(field({ zhCN: "中文", enUS: "English" })).toBe("中文");
    expect(field({ zhCN: "", enUS: "English" })).toBe("English");
    expect(field(42)).toBe("42");
    expect(field(null)).toBe("");
  });
});
