import { describe, expect, it } from "vitest";
import { PRESETS } from "./data";
import { difficultyList, playerName, selectedDifficulty, setupRequest, type CustomPreset, type JourneyForm } from "./journey";

/** 一份不带玩家名的最小表单；每条用例只改自己关心的字段。 */
const form: JourneyForm = { name: "", seed: "", mode: "adventure", preset: 0, player: "", avatar: null, customs: [] };

it("restores a named preset in its own mode and falls back to its base if removed", () => {
  const standard: CustomPreset = { Name: "同名", Index: 3, Mode: "adventure", Data: { difficulty: "hard", minimum_mutators: 4 } };
  const expedition: CustomPreset = { Name: "同名", Index: 4, Mode: "expedition", Data: { difficulty: "brutal", act_mutations_1: 0 } };
  const customs = [standard, expedition];
  const entries = difficultyList(PRESETS, customs, "adventure");
  const index = selectedDifficulty(entries, { index: standard.Index, name: standard.Name });
  expect(entries[index].custom).toBe(standard);
  expect(setupRequest("raynor", { ...form, customs, preset: index }, PRESETS).custom).toEqual(standard.Data);
  expect(selectedDifficulty(difficultyList(PRESETS, [expedition], "adventure"), { index: 3, name: "同名" })).toBe(3);
});

it("includes the seal once in Mengsk's total without changing the chosen base", () => {
  const custom: CustomPreset = { Name: "自定义", Index: 4, Mode: "expedition", Data: { starting_credits: 750 } };
  const entries = difficultyList(PRESETS, [custom], "expedition", "mengsk");
  // 六档内置（休闲…梦魇，残酷与梦魇都是 400）加一条自定义（750）。
  [3150, 2600, 2000, 950, 900, 900, 1250].forEach((amount, i) => {
    expect(entries[i].openingHint).toBe(`初始军费　${amount}（含天命玉玺 +500）`);
    expect(entries[i].summary).toContain(entries[i].openingHint);
  });
  expect(custom.Data.starting_credits).toBe(750);
  expect(difficultyList(PRESETS, [], "adventure", "mengsk")[4].openingHint).toContain("900");
  expect(difficultyList(PRESETS, [], "endless", "mengsk")[4].openingHint).toBeUndefined();
  expect(difficultyList(PRESETS, [], "expedition", "raynor")[4].summary).toContain("初始军费　400");
});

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
