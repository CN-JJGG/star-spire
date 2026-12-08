import { describe, expect, it } from "vitest";
import type { Frame } from "../protocol/frames";
import { frames } from "./store";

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
  it("console 累积并截到 650 行", () => {
    frames.reset();
    for (let i = 0; i < 700; i += 1) frames.push(frame("console", { message: String(i) }));
    const lines = frames.getSnapshot().console;
    expect(lines).toHaveLength(650);
    expect(lines.at(-1)).toBe("699");
  });

  it("notice 只保留最新一条（OverlayPanel.cs 的去重依据）", () => {
    frames.reset();
    frames.push(frame("notice", { message: "一" }));
    frames.push(frame("notice", { message: "二" }));
    expect(frames.getSnapshot().notice?.message).toBe("二");
  });
});
