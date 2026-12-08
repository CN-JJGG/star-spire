import { describe, expect, it } from "vitest";
import { homeMetrics } from "./layout";

/** 期望值是拿 HomeMenu.cs:50-84 的算式手算的，不是再跑一遍被测代码。 */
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
    expect(m.brief.fontSize).toBeCloseTo(1600 / 91, 6);
    expect(m.brief.lineHeight).toBeCloseTo((1600 / 91) * 1.6, 6);
    expect(m.columnWidth).toBeCloseTo(576, 6);
    expect(m.titleHeight).toBeCloseTo(252, 6);
    expect(m.newJourney.height).toBeCloseTo(50.4, 6);
    expect(m.newJourney.fontSize).toBeCloseTo(19.8, 6);
    expect(m.readJourney.marginTop).toBeCloseTo(30.6, 6); // max(2, 81-50.4)
    expect(m.readJourney.fontSize).toBeCloseTo(15.75, 6);
    expect(m.toolLink.height).toBeCloseTo(37.35, 6);
    expect(m.quit.width).toBeCloseTo(416, 6);
    expect(m.quit.marginBottom).toBeCloseTo(52.2, 6);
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
    // clamp 下限：小窗口的字号下限是 14
    expect(homeMetrics(300, 300)?.brief.fontSize).toBe(14);
  });

  it("窗口没有尺寸时返回 null（HomeMenu.cs:51）", () => {
    expect(homeMetrics(0, 900)).toBeNull();
    expect(homeMetrics(900, 0)).toBeNull();
    expect(homeMetrics(-1, -1)).toBeNull();
  });
});
