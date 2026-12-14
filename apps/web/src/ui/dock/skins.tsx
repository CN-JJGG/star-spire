import "./skins.css";

/**
 * 底栏六套皮肤（ui/dock.tsx 用）—— 一个指挥官一条，一眼能认出是谁的导航条。
 *
 * 皮肤只给造型：外框底纹、底板切角与底纹、分隔、选中态（全部在 skins.css，按种族分三套设计语言）。
 * 尺寸、命中区、序号位置、选中态语义六套完全一致。
 */

export type DockSkin = "terran" | "zerg" | "protoss" | "dominion" | "infested" | "primal";

const SKIN_OF: Record<string, DockSkin> = {
  raynor: "terran",
  abathur: "zerg",
  kerrigan: "zerg",
  artanis: "protoss",
  mengsk: "dominion",
  stukov: "infested",
  dehaka: "primal",
};

/** 指挥官 → 皮肤；认不出来（以后新加的指挥官）返回 null，底栏退回中性的 monohud 原样。 */
export const skinOf = (commander: string): DockSkin | null => SKIN_OF[commander] ?? null;
