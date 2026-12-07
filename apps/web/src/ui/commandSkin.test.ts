import { describe, expect, it } from "vitest";
import { caps, drawCaps, edges, skinFile, sliceCap } from "./commandSkin";

/**
 * 守 CommandSkin.cs 的切换表：贴图名 / 切片 / 铺开边宽都是从源码逐行抄来的常量，
 * 抄错一位在界面上只表现为「边框糊了」，只能靠这张表拦住。
 */
describe("CommandSkin 切片表（CommandSkin.cs:13-76）", () => {
  it("默认按钮状态落到 taskbarsmall 贴图", () => {
    expect(skinFile("up")).toBe("sc2_ui_glues_bluebuttons_taskbarsmallup.png");
    expect(skinFile("down")).toBe("sc2_ui_glues_bluebuttons_taskbarsmalldown.png");
  });

  it("panel / row / nav / tooltip / draft 各有自己的贴图", () => {
    expect(skinFile("panel")).toBe("ui_battlenet_glues_pageassets_dialogstandardborder_noglow.png");
    expect(skinFile("row-hover")).toBe("ui_battlenet_glues_pageassets_listitem_hover.png");
    expect(skinFile("nav-terran-lit")).toBe("nav-terran-lit.png");
    expect(skinFile("tooltip-lobby")).toBe("ui_battlenet_tooltip_outline.png");
    expect(skinFile("tooltip-terran")).toBe("ui_tooltip_frame_terran.png");
    expect(skinFile("draft")).toBe("hud_btn_bg_ability_blank.png");
    expect(skinFile("primal-claw-frame")).toBe("Primal/primal-claw-frame.png");
    expect(skinFile("terran-btn-up")).toBe("Factions/terran-btn-up.png");
  });

  it("切片半径：draft 16 / panel 18 / tooltip 宽÷3 / 其余 12（CommandSkin.cs:44）", () => {
    expect(sliceCap("draft", 100)).toBe(16);
    expect(sliceCap("panel", 100)).toBe(18);
    expect(sliceCap("tooltip-terran", 300)).toBe(100);
    expect(sliceCap("up", 300)).toBe(12);
  });

  it("阵营按钮的 capX 比面板窄一半（CommandSkin.cs:53-54）", () => {
    expect(caps("terran-btn-up", 400, 100)).toEqual({ x: 26, y: 16 });
    expect(caps("protoss-btn-up", 400, 100)).toEqual({ x: 44, y: 16 });
    expect(caps("terran-panel", 400, 100)).toEqual({ x: 22, y: 22 });
  });

  it("原始进化腔的爪形框是 44/44（CommandSkin.cs:55-68）", () => {
    expect(caps("primal-claw-frame", 400, 400)).toEqual({ x: 44, y: 44 });
    expect(caps("primal-panel", 400, 400)).toEqual({ x: 36, y: 36 });
    expect(caps("primal-btn-up", 400, 400)).toEqual({ x: 22, y: 14 });
  });

  it("尺寸未知时不夹出负数——负切片是非法值，会让 border-image 整条失效（CommandSkin.cs:35-36）", () => {
    // Skin.tsx 在非 tooltip 状态拿不到贴图尺寸，传的就是 (0,0)。基线用 PixelWidth（恒 ≥1）所以夹不出负数。
    expect(caps("up", 0, 0)).toEqual({ x: 12, y: 12 });
    expect(caps("terran-btn-up", 0, 0)).toEqual({ x: 26, y: 16 });
    expect(caps("primal-claw-frame", 0, 0)).toEqual({ x: 44, y: 44 });
    for (const state of ["up", "over", "down", "disabled", "panel", "row-normal", "terran-card"]) {
      expect(caps(state, 0, 0).x).toBeGreaterThan(0);
      expect(caps(state, 0, 0).y).toBeGreaterThan(0);
    }
  });

  it("量到真实尺寸后按像素夹：真实尺寸与 0 是两组，任何状态都 ≥1", () => {
    // 真实像素宽度取自 public/theme/Blizzard 下的贴图（见 Skin.tsx 的 measure）
    expect(caps("tooltip-terran", 76, 76)).toEqual({ x: 25, y: 25 });
    expect(caps("tooltip-lobby", 84, 84)).toEqual({ x: 28, y: 28 });
    expect(caps("draft", 73, 76)).toEqual({ x: 16, y: 16 });
    expect(caps("panel", 452, 132)).toEqual({ x: 18, y: 18 });
    expect(caps("row-normal", 52, 52)).toEqual({ x: 12, y: 12 });
    expect(caps("terran-card", 96, 96)).toEqual({ x: 22, y: 22 });
    expect(caps("terran-card-hover", 128, 128)).toEqual({ x: 22, y: 22 });
    expect(caps("protoss-btn-up", 256, 54)).toEqual({ x: 44, y: 16 });
    expect(caps("up", 62, 62)).toEqual({ x: 12, y: 12 });
    expect(caps("primal-panel", 256, 256)).toEqual({ x: 36, y: 36 });
    expect(caps("primal-card", 72, 72)).toEqual({ x: 14, y: 14 });
    // 极小图：夹到 (像素-1)/2 后仍 ≥1
    expect(caps("tooltip-lobby", 2, 2)).toEqual({ x: 1, y: 1 });
    expect(caps("terran-panel", 3, 3)).toEqual({ x: 1, y: 1 });
    const states = ["up", "over", "down", "disabled", "panel", "market-frame", "draft", "row-hover", "nav-terran-lit",
      "tooltip-lobby", "tooltip-terran", "terran-btn-up", "protoss-btn-up", "swarm-card", "infested-panel", "dominion-card-hover",
      "primal-claw-frame", "primal-panel", "primal-btn-up", "primal-card"];
    for (const state of states) {
      const sized = caps(state, 96, 72);
      expect(sized.x).toBeGreaterThanOrEqual(1);
      expect(sized.y).toBeGreaterThanOrEqual(1);
      expect(sized.x).toBeLessThanOrEqual(48);
      expect(sized.y).toBeLessThanOrEqual(36);
      const estimated = caps(state, 0, 0);
      expect(estimated.x).toBeGreaterThanOrEqual(1);
      expect(estimated.y).toBeGreaterThanOrEqual(1);
    }
  });

  it("铺开边宽另有表：tooltip 用切片中心块宽（CommandSkin.cs:69-76）", () => {
    expect(drawCaps("up", 0)).toEqual({ x: 10, y: 10 });
    expect(drawCaps("primal-claw-frame", 0)).toEqual({ x: 26, y: 26 });
    expect(drawCaps("tooltip-terran", 57)).toEqual({ x: 57, y: 57 });
    expect(drawCaps("terran-card", 0)).toEqual({ x: 12, y: 12 });
  });

  it("Edges 的边宽永远不超过长度一半（CommandSkin.cs:78-84）", () => {
    expect(edges(100, 10)).toEqual([0, 10, 90, 100]);
    expect(edges(12, 10)).toEqual([0, 6, 6, 12]);
  });
});
