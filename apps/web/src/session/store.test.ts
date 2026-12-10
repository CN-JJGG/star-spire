import { describe, expect, it } from "vitest";
import type { Frame } from "../protocol/frames";
import { frames, latestSupport } from "./store";

const frame = (event: string, extra: Record<string, unknown> = {}): Frame =>
  ({ event, seq: 0, ...extra }) as unknown as Frame;

/**
 * 帧 store 的合并语义照 BridgeWindow.xaml.cs:66-116：每种帧留最新一份，
 * 控制台是累积的，提示只留最新一条。抄错的表现是「面板停在上一帧」。
 */
describe("帧 store", () => {
  it("同一 event 只留最新一帧", () => {
    frames.reset();
    frames.push(frame("route", { credits: 1 }));
    frames.push(frame("route", { credits: 2 }));
    const state = frames.getSnapshot();
    expect(state.count).toBe(2);
    expect((state.route as Record<string, unknown>).credits).toBe(2);
  });

  // OptionsDialog.cs:160 —— 控制台上限 650 行
  it("console 只保留最近 650 条，累计计数跨 reset 保留", () => {
    frames.reset();
    const countBefore = frames.getSnapshot().consoleCount;
    for (let i = 0; i < 700; i += 1) frames.push(frame("console", { message: String(i) }));
    const { console: lines, consoleCount } = frames.getSnapshot();
    expect(lines).toHaveLength(650);
    expect(lines.at(-1)).toBe("699");
    expect(consoleCount).toBe(countBefore + 700);

    frames.push(frame("route"));
    frames.setConnected(true);
    expect(frames.getSnapshot().consoleCount).toBe(consoleCount);

    frames.reset();
    expect(frames.getSnapshot().console).toEqual([]);
    expect(frames.getSnapshot().consoleCount).toBe(consoleCount);
    frames.push(frame("console", { message: "新会话" }));
    expect(frames.getSnapshot().consoleCount).toBe(consoleCount + 1);
  });

  it("notice 只保留最新一条（OverlayPanel.cs 的去重依据）", () => {
    frames.reset();
    frames.push(frame("notice", { message: "一" }));
    frames.push(frame("notice", { message: "二" }));
    expect(frames.getSnapshot().notice?.message).toBe("二");
  });

  it("updates the wallet from any balance snapshot without replacing the route", () => {
    frames.reset();
    const route = frame("route", { seq: 1, credits: 100, creditFloor: 0 });
    frames.push(route);
    frames.push(frame("facility", { seq: 2, credits: 75, creditFloor: 0 }));
    expect(frames.getSnapshot().wallet?.credits).toBe(75);
    frames.push(frame("wallet", { seq: 5, credits: -25, creditFloor: -300 }));
    frames.push(frame("shop", { seq: 3, credits: 80, creditFloor: 0 }));
    frames.push(frame("briefing", { seq: 6, credits: { base: 100 } }));
    expect(frames.getSnapshot().wallet).toEqual({ seq: 5, credits: -25, creditFloor: -300 });
    expect(frames.getSnapshot().route).toBe(route);
    frames.reset();
    expect(frames.getSnapshot().wallet).toBeNull();
  });

  it("refreshes support and unclaimed drops without publishing a route", () => {
    frames.reset();
    const route = frame("route", { seq: 1, support: [], gearEnabled: true, unclaimed: 0 });
    frames.push(route);
    expect(latestSupport(frames.getSnapshot())).toBe(route);
    const bought = frame("support", { seq: 3, support: [{ name: "矿骡空投" }], gearEnabled: true, unclaimed: 0 });
    frames.push(bought);
    frames.push(frame("inventory", { seq: 4 }));
    expect(latestSupport(frames.getSnapshot())).toBe(bought);
    expect(frames.getSnapshot().route).toBe(route);
    const discarded = frame("support", { seq: 5, support: [], gearEnabled: true, unclaimed: 1 });
    frames.push(discarded);
    frames.push(frame("route", { seq: 2, support: [] }));
    expect(latestSupport(frames.getSnapshot())).toBe(discarded);
    frames.reset();
    expect(latestSupport(frames.getSnapshot())).toBeNull();
  });
});
