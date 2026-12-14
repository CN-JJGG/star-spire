import { describe, expect, it } from "vitest";
import { itemArt as resolveItemArt } from "../assets";
import { pub } from "../paths";
import { itemArt } from "./theme";

describe("itemArt 候选匹配", () => {
  it("精确文件名原样命中", () => {
    expect(itemArt("assets/icons/btn-unit-terran-marine.png")).toBe("assets/icons/btn-unit-terran-marine.png");
  });

  it("缺阵营段时按 token 签名补全", () => {
    expect(itemArt("D:/game/slay_assets/events/war3_btnhornofcenarius.png.webp")).toBe("assets/events/war3_btnhornofcenarius.png.webp");
    expect(itemArt("/assets/icons/btn-unit-marine.png")).toBe("assets/icons/btn-unit-terran-marine.png");
    expect(itemArt("/assets/icons/btn-unit-hydralisk.png")).toBe("assets/icons/btn-unit-zerg-hydralisk.png");
    expect(itemArt("/assets/icons/btn-unit-colossus.png")).toBe("assets/icons/btn-unit-protoss-colossus.png");
  });

  it("特征 token 唯一时也能落图", () => {
    expect(itemArt("/assets/icons/btn-special-icon-dehaka-raptor.png")).toBe("assets/icons/btn-unit-zerg-zergling-raptor.png");
  });

  it("同名换图时走显式别名", () => {
    expect(itemArt("/assets/icons/btn-unit-royalguard.png")).toBe("assets/icons/btn-unit-terran-maraudermengsk.png");
    expect(itemArt("/assets/icons/btn-upgrade-terran-armorlevel1.png")).toBe("assets/icons/btn-upgrade-terran-infantryarmorlevel1.png");
  });

  it("事件图落到 assets/events/：真名，以及帧里写错的名字", () => {
    expect(itemArt("/assets/icons/war3_btnamuletofthewild.png")).toBe("assets/events/war3_btnamuletofthewild.png");
    // 帧里少了 e（thwild），靠显式别名指回真名
    expect(itemArt("/assets/icons/war3_btnamuletofthwild.png")).toBe("assets/events/war3_btnamuletofthewild.png");
    expect(itemArt("war3_btnamulet.png")).toBe("assets/events/war3_btnamulet.png");
  });

  it("后端绝对路径按目录归位（指挥官遗物在 commanders/，不再塞进 icons/）", () => {
    expect(itemArt("D:\\game\\slay_assets\\commanders\\mengsk_icon.png")).toBe("assets/commanders/mengsk_icon.png");
    expect(itemArt("D:/game/slay_assets/commanders/stukov_icon.png")).toBe("assets/commanders/stukov_icon.png");
    expect(itemArt("D:/game/slay_assets/effects/zzzqqq.png")).toBe("assets/effects/zzzqqq.png");
  });

  it("对不上唯一候选就保留原路径（交给 AssetImage 报缺口）", () => {
    expect(itemArt("/assets/icons/btn-unit-nonexistent.png")).toBe("assets/icons/btn-unit-nonexistent.png");
  });
});

describe("itemArt mod 图标目录", () => {
  // 数据里写作裸名 icons\x.png；图只在 Runtime/Archipelago/slay_stukov_heart/icons 下
  const STUKOV_ICONS = [
    "btn-building-stukov-infestedcolonisthut.png",
    "btn-unit-collection-reaper-junker.png",
    "btn-unit-zerg-infestedcolonist.png",
    "infestedfirebaticon.png",
    "infestedghosticon.png",
    "infestedgoliathicon.png",
    "infestedhercicon.png",
    "infestedtransporticon.png",
    "infestedvultureicon.png",
  ];

  it.each(STUKOV_ICONS)("裸名 %s 落到 slay_stukov_heart/icons", (name) => {
    const expected = `Runtime/Archipelago/slay_stukov_heart/icons/${name}`;
    expect(itemArt(`icons\\${name}`)).toBe(expected);
    expect(itemArt(name)).toBe(expected);
  });

  it("顶栏支援格的治疗图落到显式别名", () => {
    expect(itemArt("icons\\btn-ability-terran-heal.png")).toBe("assets/icons/icon-health-nobg.png");
    expect(itemArt("btn-ability-terran-heal.png")).toBe("assets/icons/icon-health-nobg.png");
  });
});

describe("runtime 图标路径", () => {
  it.each([
    ["../slay_stukov_experiments/icons/btn-icon-infested-marine_zealot.png",
      "Runtime/Archipelago/slay_stukov_experiments/icons/btn-icon-infested-marine_zealot.png"],
    ["../slay_stukov_heart/icons/hero/btn-ability-zerg-corrosiveblast.png",
      "Runtime/Archipelago/slay_stukov_heart/icons/hero/btn-ability-zerg-corrosiveblast.png"],
    ["D:\\Game\\Runtime\\Archipelago\\slay_stukov_heart\\icons\\hero\\btn-ability-zerg-corrosiveblast.png",
      "Runtime/Archipelago/slay_stukov_heart/icons/hero/btn-ability-zerg-corrosiveblast.png"],
    ["D:/Game/Runtime/Archipelago/slay_stukov_experiments/icons/btn-unit-infested-aberration_mitoscarab.png",
      "Runtime/Archipelago/slay_stukov_experiments/icons/btn-unit-infested-aberration_mitoscarab.png"],
  ])("保留模组图标的目录 %s", (given, expected) => {
    expect(resolveItemArt(given)).toBe(expected);
    expect(itemArt(given)).toBe(expected);
    expect(pub(given)).toBe(pub(expected));
  });
});
