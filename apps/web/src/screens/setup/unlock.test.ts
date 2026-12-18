import { describe, expect, it } from "vitest";
import {
  COMING_SOON_LABEL,
  isChainLocked,
  isComingSoon,
  isPreviewOnly,
  lockHint,
  OFFICERS,
  selectionLabel,
  UNLOCK_REQUIRES,
} from "./data";
import { validateLobby } from "./journey";

const officer = (id: string) => OFFICERS.find((o) => o.Id === id)!;

describe("主线指挥官解锁链", () => {
  it("默认只解锁雷诺，其余主线指挥官按顺序等前一位通关", () => {
    expect(OFFICERS.map((o) => o.Id).slice(0, 4)).toEqual(["raynor", "kerrigan", "artanis", "mengsk"]);
    expect(UNLOCK_REQUIRES).toEqual({ kerrigan: "raynor", artanis: "kerrigan", mengsk: "artanis" });
    expect(isChainLocked("raynor", [])).toBe(false);
    expect(isChainLocked("kerrigan", [])).toBe(true);
    expect(lockHint("kerrigan", [])).toBe("先以雷诺通关一周目后解锁。");
    expect(lockHint("artanis", ["raynor"])).toBe("先以凯瑞甘通关一周目后解锁。");
    expect(lockHint("kerrigan", ["raynor"])).toBe("");
  });

  it("雷诺通关一周目后解锁凯瑞甘，凯瑞甘通关后解锁阿塔尼斯，阿塔尼斯通关后解锁蒙斯克", () => {
    expect(isChainLocked("kerrigan", ["raynor"])).toBe(false);
    expect(isChainLocked("artanis", ["raynor"])).toBe(true);
    expect(isChainLocked("artanis", ["raynor", "kerrigan"])).toBe(false);
    expect(isChainLocked("mengsk", ["raynor", "kerrigan"])).toBe(true);
    expect(isChainLocked("mengsk", ["raynor", "kerrigan", "artanis"])).toBe(false);
  });

  it("选角页标签：未解锁标「未解锁」，开发中三位标「开发中，敬请期待」", () => {
    expect(selectionLabel(officer("kerrigan"), false, false, false, [])).toBe("凯瑞甘（未解锁）");
    expect(selectionLabel(officer("kerrigan"), false, false, false, ["raynor"])).toBe("凯瑞甘");
    for (const id of ["stukov", "dehaka", "abathur"]) {
      expect(isComingSoon(id)).toBe(true);
      expect(isPreviewOnly(id)).toBe(true);
      expect(selectionLabel(officer(id))).toBe(`${officer(id).Name}（${COMING_SOON_LABEL}）`);
    }
  });

  it("开发中 / 未解锁的指挥官都不能开始旅程", () => {
    expect(validateLobby("raynor", "", true)).toBeNull();
    expect(validateLobby("kerrigan", "", true)).toBe("先以雷诺通关一周目后解锁。");
    expect(validateLobby("kerrigan", "", true, false, false, false, ["raynor"])).toBeNull();
    expect(validateLobby("stukov", "", true)).toBe(`该指挥官${COMING_SOON_LABEL}。`);
    // 实验通道解锁后仍可正常开局
    expect(validateLobby("stukov", "", true, true)).toBeNull();
  });
});
