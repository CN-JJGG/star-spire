import { describe, expect, it } from "vitest";
import { homeMetrics } from "./layout";

/** 期望值是拿 HomeMenu.cs:50-84 与 layout.ts 里的算式手算的，不是再跑一遍被测代码。 */
describe("homeMetrics", () => {
  it("1600×900：非 compact 全量复算", () => {
    const m = homeMetrics(1600, 900);
    expect(m).not.toBeNull();
    if (!m) return;
    expect(m.compact).toBe(false);
    expect(m.safeWidth).toBe(1600);
    expect(m.inset).toBe(0);
    expect(m.layout.left).toBeCloseTo(144, 6); // 0 + 1600*.09
    expect(m.layout.top).toBeCloseTo(18, 6); // 900*.02
    expect(m.layout.right).toBeCloseTo(112, 6); // 0 + 1600*.07
    expect(m.layout.bottom).toBeCloseTo(31.5, 6); // 900*.035
    expect(m.consoleHeight).toBeCloseTo(567, 6); // clamp(900*.63,365,660)
    expect(m.brief.fontSize).toBeCloseTo(1600 / 96, 6);
    expect(m.brief.lineHeight).toBeCloseTo((1600 / 96) * 1.6, 6);
    expect(m.columnWidth).toBeCloseTo(576, 6);
    expect(m.titleHeight).toBeCloseTo(252, 6);
    expect(m.titleWidth).toBeCloseTo((252 * 1855) / 848, 6); // min(576, 252*1855/848)
    expect(m.subtitle.fontSize).toBe(14);
    expect(m.subtitle.marginTop).toBeCloseTo(12.6, 6);
    // 菜单：标题块底（252+12.6+14*1.5）再让 45
    expect(m.menu.top).toBeCloseTo(252 + 12.6 + 21 + 45, 6);
    expect(m.menu.width).toBeCloseTo(416, 6); // 1600*.26
    expect(m.menu.gap).toBeCloseTo(8.1, 6);
    expect(m.menu.sectionGap).toBeCloseTo(23.4, 6);
    expect(m.menu.heroHeight).toBeCloseTo(63, 6);
    expect(m.menu.heroFontSize).toBeCloseTo(21.6, 6);
    expect(m.menu.actionHeight).toBeCloseTo(50.4, 6);
    expect(m.menu.actionFontSize).toBeCloseTo(18, 6);
    expect(m.menu.rowHeight).toBeCloseTo(39.6, 6);
    expect(m.menu.rowFontSize).toBeCloseTo(15.75, 6);
    expect(m.world.size).toBeCloseTo(1040, 6);
    expect(m.world.left).toBeCloseTo(776, 6); // 1600*.81 - 520
    expect(m.world.top).toBeCloseTo(-31.2, 6); // 468 - 499.2
    expect(m.moon.size).toBeCloseTo(85.5, 6);
    expect(m.moon.left).toBeCloseTo(800, 6);
    expect(m.moon.top).toBeCloseTo(153, 6);
    expect(m.orbitFar.width).toBeCloseTo(2000, 6);
    expect(m.orbitFar.left).toBeCloseTo(128, 6);
    expect(m.orbitNear.height).toBeCloseTo(630, 6);
  });

  it("菜单整列（含两处分组间距）在常见窗口里都不溢出底边", () => {
    for (const [w, h] of [[1024, 615], [1280, 720], [1600, 900], [1920, 1080], [2560, 1440]]) {
      const m = homeMetrics(w, h);
      expect(m).not.toBeNull();
      if (!m) continue;
      const k = m.menu;
      // 主按钮 + 2 个次按钮（继续 / 读取）+ 5 条普通行 + 退出；6 个行距，另有两处分组间距
      const height = k.heroHeight + 2 * k.actionHeight + 6 * k.rowHeight + 6 * k.gap + 2 * k.sectionGap;
      expect(m.layout.top + k.top + height).toBeLessThanOrEqual(h - 20);
    }
  });

  it("compact 阈值：w<1024 或 h<615", () => {
    expect(homeMetrics(1024, 900)?.compact).toBe(false);
    expect(homeMetrics(1023.9, 900)?.compact).toBe(true);
    expect(homeMetrics(1600, 615)?.compact).toBe(false);
    expect(homeMetrics(1600, 614.9)?.compact).toBe(true);
    // compact 时 HomeConsole.Height 固定 355（HomeMenu.cs:59）
    expect(homeMetrics(800, 500)?.consoleHeight).toBe(355);
  });

  it("safeWidth 被 h*2.05 夹住，inset 随之出现", () => {
    // w 比 h*2.05 还窄：safeWidth 取 w
    expect(homeMetrics(800, 900)?.safeWidth).toBe(800);
    expect(homeMetrics(800, 900)?.inset).toBe(0);
    // w 比 h*2.05 宽：safeWidth 被 h*2.05 夹住，两侧留 inset
    expect(homeMetrics(2400, 800)?.safeWidth).toBeCloseTo(1640, 6);
    expect(homeMetrics(2400, 800)?.inset).toBeCloseTo(380, 6);
    // 内容按 safeWidth 排，不按窗口宽（HomeMenu.cs:58）
    expect(homeMetrics(2400, 800)?.layout.left).toBeCloseTo(527.6, 6); // 380 + 1640*.09
    // clamp 下限：小窗口的字号下限是 15
    expect(homeMetrics(300, 300)?.brief.fontSize).toBe(15);
  });

  it("窗口没有尺寸时返回 null（HomeMenu.cs:51）", () => {
    expect(homeMetrics(0, 900)).toBeNull();
    expect(homeMetrics(900, 0)).toBeNull();
    expect(homeMetrics(-1, -1)).toBeNull();
  });

  it("控件尺寸档位放大主菜单行高与字号，装不下时按可用高度收回", () => {
    const base = homeMetrics(2560, 1440, 100)!;
    const big = homeMetrics(2560, 1440, 130)!;
    expect(big.menu.rowHeight).toBeCloseTo(base.menu.rowHeight * 1.3, 6);
    expect(big.menu.rowFontSize).toBeCloseTo(base.menu.rowFontSize * 1.3, 6);
    expect(big.menu.heroHeight).toBeCloseTo(base.menu.heroHeight * 1.3, 6);
    expect(big.menu.width).toBeGreaterThan(base.menu.width);
    expect(big.menu.width).toBeLessThanOrEqual(big.columnWidth);
    const column = (m: NonNullable<typeof base>) =>
      m.menu.heroHeight + 2 * m.menu.actionHeight + 6 * m.menu.rowHeight + 6 * m.menu.gap + 2 * m.menu.sectionGap;
    expect(big.layout.top + big.menu.top + column(big)).toBeLessThanOrEqual(1440 - 20);
    // 900 高的窗口装不下 130%，按可用高度收回，但至少仍比标准档大且不溢出底边
    const tightBase = homeMetrics(1600, 900, 100)!;
    const tight = homeMetrics(1600, 900, 130)!;
    expect(tight.menu.rowHeight).toBeGreaterThan(tightBase.menu.rowHeight);
    expect(tight.menu.rowHeight).toBeLessThan(tightBase.menu.rowHeight * 1.3);
    expect(tight.layout.top + tight.menu.top + column(tight)).toBeLessThanOrEqual(900 - 20);
  });
});
