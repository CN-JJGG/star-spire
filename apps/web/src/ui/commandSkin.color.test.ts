import { describe, expect, it } from "vitest";
import { skinFile } from "./commandSkin";

/**
 * 纯色皮肤状态（SectorTab 的 Border 底色，BridgeWindow.xaml:21/:26/:28）：它们借 .ss-skin-layer 当色块，
 * 不会落到贴图路径上 —— 落到贴图路径就是一个无提示的 404（probe() 只 warn）+ 一块空底。
 */
describe("纯色皮肤状态", () => {
  it("sector-bg / -hover / -selected 不映射到贴图文件", () => {
    for (const state of ["sector-bg", "sector-bg-hover", "sector-bg-selected"]) {
      expect(skinFile(state)).not.toMatch(/\.png$/);
    }
  });

  it("普通状态仍是 Theme/Blizzard 下的 .png", () => {
    expect(skinFile("panel")).toMatch(/^ui_battlenet_glues_pageassets_dialogstandardborder_noglow\.png$/);
    expect(skinFile("dominion-btn-up")).toMatch(/^Factions\/dominion-btn-up\.png$/);
  });
});
