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
  const hint = "以雷诺、凯瑞甘、阿塔尼斯任意一位通关一周目后解锁。";

  it("默认解锁前三位主线指挥官，蒙斯克需要任意一位初始指挥官通关", () => {
    expect(OFFICERS.map((o) => o.Id).slice(0, 4)).toEqual(["raynor", "kerrigan", "artanis", "mengsk"]);
    expect(UNLOCK_REQUIRES).toEqual({ mengsk: ["raynor", "kerrigan", "artanis"] });
    expect(isChainLocked("raynor", [])).toBe(false);
    expect(isChainLocked("kerrigan", [])).toBe(false);
    expect(isChainLocked("artanis", [])).toBe(false);
    expect(isChainLocked("mengsk", [])).toBe(true);
    expect(lockHint("mengsk", [])).toBe(hint);
    expect(lockHint("kerrigan", [])).toBe("");
    expect(lockHint("artanis", [])).toBe("");
  });

  it("任意一位初始指挥官通关一周目都解锁蒙斯克", () => {
    for (const cleared of ["raynor", "kerrigan", "artanis"]) {
      expect(isChainLocked("mengsk", [cleared])).toBe(false);
      expect(lockHint("mengsk", [cleared])).toBe("");
    }
    expect(lockHint("mengsk", [])).toBe(hint);
    expect(isChainLocked("mengsk", ["unlocked:mengsk"])).toBe(false);
  });

  it("选角页标签：未解锁标「未解锁」，开发中三位标「开发中，敬请期待」", () => {
    expect(selectionLabel(officer("mengsk"), false, false, false, [])).toBe("蒙斯克（未解锁）");
    expect(selectionLabel(officer("mengsk"), false, false, false, ["artanis"])).toBe("蒙斯克");
    expect(selectionLabel(officer("mengsk"), false, false, false, ["raynor"])).toBe("蒙斯克");
    expect(selectionLabel(officer("kerrigan"), false, false, false, [])).toBe("凯瑞甘");
    expect(selectionLabel(officer("artanis"), false, false, false, [])).toBe("阿塔尼斯");
    for (const id of ["stukov", "dehaka", "abathur"]) {
      expect(isComingSoon(id)).toBe(true);
      expect(isPreviewOnly(id)).toBe(true);
      expect(selectionLabel(officer(id))).toBe(`${officer(id).Name}（${COMING_SOON_LABEL}）`);
    }
  });

  it("开发中 / 未解锁的指挥官都不能开始旅程", () => {
    expect(validateLobby("raynor", "", true)).toBeNull();
    expect(validateLobby("kerrigan", "", true)).toBeNull();
    expect(validateLobby("artanis", "", true)).toBeNull();
    expect(validateLobby("mengsk", "", true)).toBe(hint);
    expect(validateLobby("mengsk", "", true, false, false, false, ["artanis"])).toBeNull();
    expect(validateLobby("mengsk", "", true, false, false, false, ["raynor"])).toBeNull();
    expect(validateLobby("mengsk", "", true, false, false, false, ["kerrigan"])).toBeNull();
    expect(validateLobby("stukov", "", true)).toBe(`该指挥官${COMING_SOON_LABEL}。`);
    // 实验通道解锁后仍可正常开局
    expect(validateLobby("stukov", "", true, true)).toBeNull();
  });
});
