import { describe, expect, it } from "vitest";
import { pub } from "./paths";

describe("pub 归一规则", () => {
  it("绝对路径按目录归位，不再一律落到 assets/icons", () => {
    expect(pub("D:/game/slay_assets/commanders/mengsk_icon.png")).toBe("/assets/commanders/mengsk_icon.png");
    expect(pub("D:/game/slay_assets/icons/btn-unit-terran-marine.png")).toBe("/assets/icons/btn-unit-terran-marine.png");
  });
});
