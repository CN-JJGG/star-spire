import { describe, expect, it } from "vitest";
import { itemArt } from "./theme";

describe("itemArt 候选匹配", () => {
  it("精确文件名原样命中", () => {
    expect(itemArt("assets/icons/btn-unit-terran-marine.png")).toBe("assets/icons/btn-unit-terran-marine.png");
  });

  it("缺阵营段时按 token 签名补全", () => {
    expect(itemArt("/assets/icons/btn-unit-marine.png")).toBe("assets/icons/btn-unit-terran-marine.png");
    expect(itemArt("/assets/icons/btn-unit-hydralisk.png")).toBe("assets/icons/btn-unit-zerg-hydralisk.png");
    expect(itemArt("/assets/icons/btn-unit-colossus.png")).toBe("assets/icons/btn-unit-protoss-colossus.png");
  });

  it("特征 token 唯一时也能落图", () => {
    expect(itemArt("/assets/icons/btn-special-icon-dehaka-raptor.png")).toBe("assets/icons/btn-unit-zerg-zergling-raptor.png");
  });

  it("对不上唯一候选就保留原路径（交给 AssetImage 报缺口）", () => {
    expect(itemArt("/assets/icons/btn-unit-royalguard.png")).toBe("assets/icons/btn-unit-royalguard.png");
  });
});
