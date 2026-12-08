/**
 * 指挥官页的主题数据：六个指挥官各自的名字、归属、强调色，以及跨页共用的品质色与图标路径归一。
 * 视觉参数一律走 styles/commander.css 的 --ck-* 令牌，这里只给数据。
 */

import { EFFECT_NAMES, ICON_NAMES } from "../../data/asset-index";

export type CommanderId = "raynor" | "kerrigan" | "artanis" | "mengsk" | "stukov" | "dehaka";

export interface CommanderLook {
  id: string;
  /** 设施名（Facility.cs:13-21 FacilityTitle） */
  title: string;
  /** 归属行（Facility.cs:186-193） */
  owner: string;
  /** 强调色（Facility.cs:167-174） */
  accent: string;
  /** 阵营前缀：皮肤与阵营音效用 */
  prefix: string;
}

const TITLES: Record<string, string> = {
  dehaka: "原始进化腔",
  stukov: "斯托科夫进化腔",
  raynor: "佣兵事务所",
  kerrigan: "凯瑞甘进化腔",
  artanis: "光影议会",
  mengsk: "帝国指挥所",
};

const OWNERS: Record<string, string> = {
  dehaka: "原始异虫 · 泽鲁斯演化系统",
  stukov: "被感染的元帅 · 亚历山大号生化实验室",
  mengsk: "泰伦帝国 · 克哈帝王御前指挥部",
  kerrigan: "刀锋女王 · 利维坦虫巢中枢",
  artanis: "达拉姆大主教 · 亚顿之矛战略议会",
  raynor: "雷诺游骑兵 · 休伯利安号军械库",
};

const ACCENTS: Record<string, string> = {
  dehaka: "#9ACD32",
  stukov: "#6CEBC6",
  mengsk: "#F57A66",
  kerrigan: "#DE92FA",
  artanis: "#76D4FF",
  raynor: "#7ECCF5",
};

const PREFIXES: Record<string, string> = {
  kerrigan: "swarm",
  stukov: "infested",
  mengsk: "dominion",
  artanis: "protoss",
  dehaka: "zerg",
  raynor: "terran",
};

export function commanderLook(id: string): CommanderLook {
  return {
    id,
    title: TITLES[id] ?? "",
    owner: OWNERS[id] ?? OWNERS.raynor,
    accent: ACCENTS[id] ?? ACCENTS.raynor,
    prefix: PREFIXES[id] ?? "terran",
  };
}

/** "#76D4FF" → "118, 212, 255"（CSS 的 rgba(var(--ck-accent-rgb), a) 要用） */
export function hexToRgb(hex: string): string {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(", ");
}

/** Market.cs:75-76 —— 品质色 */
export function rankColor(quality: number): string {
  switch (quality) {
    case 0:
    case 8:
      return "#F5DEB3";
    case 6:
      return "#40E0D0";
    case 7:
      return "#9ACD32";
    case 2:
      return "#90EE90";
    case 3:
      return "#00BFFF";
    case 4:
      return "#DA70D6";
    case 5:
      return "#FFD700";
    default:
      return "#C0C0C0";
  }
}

/** Market.cs:75-76 —— 品质名 */
export function rankName(quality: number): string {
  switch (quality) {
    case 0:
      return "初始";
    case 6:
      return "单位遗物";
    case 7:
      return "事件遗物";
    case 8:
      return "指挥官遗物";
    case 2:
      return "精良";
    case 3:
      return "稀有";
    case 4:
      return "史诗";
    case 5:
      return "传说";
    default:
      return "普通";
  }
}

/** .NET 自定义格式 "+0.##;-0.##;0"（两段式时零落在第一段） */
export function signed(value: number, zero: string): string {
  const text = String(Math.round(Math.abs(value) * 100) / 100);
  if (value > 0) return "+" + text;
  if (value < 0) return "-" + text;
  return zero;
}

/**
 * Market.cs:79-90 ItemArt —— 帧里的 icon 只写文件名词干（btn-unit-marine），图集里的真名带
 * 阵营段（btn-unit-terran-marine）；索引来自 data/asset-index.ts（脚本生成，运行期不发请求）。
 *
 * 解析顺序：精确文件名 → 去掉种类/阵营 token 后的签名（marine → terran-marine）→
 * 只在单张图里出现的特征 token（raptor → zerg-zergling-raptor）→ 同种类下的唯一 token 前缀
 * （dominion-trooper → terran-troopermengsk）。仍无唯一答案就照旧交路径让 AssetImage 报缺口。
 */
const ART_STOP = new Set(["btn", "unit", "building", "ability", "upgrade", "special", "icon", "color"]);
const ART_RACE = new Set(["terran", "zerg", "protoss"]);

type ArtFile = { file: string; dir: "icons" | "effects"; words: string[]; tokens: string[] };

const ART_FILES: ArtFile[] = [
  ...ICON_NAMES.map((file) => ({ file, dir: "icons" as const })),
  ...EFFECT_NAMES.map((file) => ({ file, dir: "effects" as const })),
].map(({ file, dir }) => {
  const words = file.replace(/\.png$/i, "").toLowerCase().split(/[-_]/).filter(Boolean);
  return { file, dir, words, tokens: words.filter((word) => !ART_STOP.has(word) && !ART_RACE.has(word)) };
});

/** 图集换了名字、token 又推不出来的同一件东西（Imperial Witness 就是帝国宣传飞艇）；对不上就留缺口。 */
const ART_ALIASES: Record<string, string> = {
  "btn-ability-healthregen-color.png": "icon-health-nobg.png",
  "btn-unit-imperial-witness.png": "btn-unit-terran-blimpmengsk.png",
};

const ART_BY_NAME = new Map<string, ArtFile>();
const ART_BY_TOKENS = new Map<string, ArtFile[]>();
const ART_BY_TOKEN = new Map<string, ArtFile[]>();
for (const entry of ART_FILES) {
  if (!ART_BY_NAME.has(entry.file.toLowerCase())) ART_BY_NAME.set(entry.file.toLowerCase(), entry);
  const key = entry.tokens.join("-");
  ART_BY_TOKENS.set(key, [...(ART_BY_TOKENS.get(key) ?? []), entry]);
  for (const token of new Set(entry.tokens)) ART_BY_TOKEN.set(token, [...(ART_BY_TOKEN.get(token) ?? []), entry]);
}

/** 精确名或唯一候选；多张图都说得通时返回 null（不猜，交占位）。 */
function artCandidate(name: string, prefer: "icons" | "effects"): ArtFile | null {
  const exact = ART_BY_NAME.get(name.toLowerCase());
  if (exact) return exact;
  const alias = ART_BY_NAME.get(ART_ALIASES[name.toLowerCase()] ?? "");
  if (alias) return alias;
  const words = name.replace(/\.png$/i, "").toLowerCase().split(/[-_]/).filter(Boolean);
  const tokens = words.filter((word) => !ART_STOP.has(word) && !ART_RACE.has(word));
  const same = ART_BY_TOKENS.get(tokens.join("-"));
  if (same) return same.find((entry) => entry.dir === prefer) ?? same[0];

  const hits = new Set<ArtFile>();
  for (const token of new Set(tokens)) {
    if ((ART_BY_TOKEN.get(token)?.length ?? 0) === 1) hits.add(ART_BY_TOKEN.get(token)![0]);
  }
  if (hits.size === 1) return [...hits][0];
  if (hits.size > 1) return null;

  const kind = words.find((word) => ART_STOP.has(word) && word !== "btn");
  const prefixed = ART_FILES.filter(
    (entry) => (!kind || entry.words.includes(kind)) && tokens.some((token) => entry.tokens.some((it) => it !== token && it.startsWith(token))),
  );
  return prefixed.length === 1 ? prefixed[0] : null;
}

export function itemArt(icon: string | null): string {
  if (!icon) return "";
  const isUrl = icon.startsWith("http://") || icon.startsWith("https://") || icon.startsWith("//");
  const local = icon.replace(/\\/g, "/").split("/").filter(Boolean).join("/");
  const name = local.split("/").pop() ?? "";
  const hit = name ? artCandidate(name, /(^|\/)effects\//.test(local) ? "effects" : "icons") : null;
  if (hit) return "assets/" + hit.dir + "/" + hit.file;
  // 索引里没有：照旧把缺前缀 / 外层路径归到 assets/，由 AssetImage 画占位并登记缺口
  const bare = isUrl ? "icons/" + name : local;
  if (bare.startsWith("assets/")) return bare;
  if (bare.startsWith("icons/") || bare.startsWith("commanders/")) return "assets/" + bare;
  return "assets/icons/" + (bare.split("/").pop() ?? bare);
}

/**
 * Market.cs:134-146 ShopBust —— 指挥官立绘的裁剪矩形 (left, top, right, bottom)，
 * 放进方形头像框时按宽放大、纵向从顶端裁（Stretch=UniformToFill + VerticalAlignment=Top）。
 */
export const BUST: Record<string, [left: number, top: number, right: number, bottom: number]> = {
  raynor: [0.1, 0.0, 0.91, 0.53],
  kerrigan: [0.32, 0.15, 0.85, 0.62],
  artanis: [0.16, 0.0, 0.8, 0.58],
  mengsk: [0.31, 0.12, 0.7, 0.58],
  stukov: [0.21, 0.05, 0.72, 0.56],
  dehaka: [0.2, 0.05, 0.75, 0.55],
};
