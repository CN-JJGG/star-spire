import { describe, expect, it } from "vitest";
import { PRESETS } from "./data";
import { playerName, setupRequest, type JourneyForm } from "./journey";

/** 一份不带玩家名的最小表单；每条用例只改自己关心的字段。 */
const form: JourneyForm = { name: "", seed: "", mode: "adventure", preset: 0, player: "", avatar: null, customs: [] };

describe("playerName", () => {
  it("留空时用当前指挥官的名字", () => {
    expect(playerName("", "raynor")).toBe("雷诺");
    expect(playerName("   ", "kerrigan")).toBe("凯瑞甘");
  });

  it("填了玩家名就用玩家名（去掉首尾空白）", () => {
    expect(playerName("  米粒  ", "raynor")).toBe("米粒");
  });

  it("还没读到指挥官时退回 Player", () => {
    expect(playerName("", undefined)).toBe("Player");
  });
});

describe("setupRequest 的 player", () => {
  it("玩家名为空时后端拿到的也是指挥官名", () => {
    expect(setupRequest("artanis", form, PRESETS).player).toBe("阿塔尼斯");
    expect(setupRequest("artanis", { ...form, player: "  " }, PRESETS).player).toBe("阿塔尼斯");
  });

  it("填了玩家名就按玩家名", () => {
    expect(setupRequest("artanis", { ...form, player: " 米粒 " }, PRESETS).player).toBe("米粒");
  });

  it("每次请求的头像来自本次草稿，默认跟随指挥官", () => {
    expect(setupRequest("artanis", { ...form, player: "米粒", avatar: "kerrigan" }, PRESETS)).toMatchObject({ player: "米粒", avatar: "kerrigan" });
    expect(setupRequest("artanis", form, PRESETS)).toMatchObject({ player: "阿塔尼斯", avatar: "artanis" });
  });

  it("始终是字符串（generate.py 按字符串读）", () => {
    expect(typeof setupRequest("raynor", { ...form, player: undefined as unknown as string }, PRESETS).player).toBe("string");
  });
});
