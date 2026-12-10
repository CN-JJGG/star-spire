import { runtimeAssetPath } from "../../ui/paths";
/**
 * story 屏的纯逻辑：Encounter.cs:82-111 的 markup 解析、Field() 取值、品级色与物品路径。
 * 与 React 无关，单测只加载这一个文件（src/ui 由其他分支改动，测试不依赖它）。
 */

/** EventText 解析结果：一段同色、可能带链接的文本。 */
export interface SceneRun {
  text: string;
  color?: string;
  shake: boolean;
  ref?: string;
}

/** Encounter.cs:85 —— 只有 ref / color / u / shake 四种标签被当作结构，其余按文字走。 */
const TOKEN = /(\[(?:\/?(?:ref|color|u|shake)(?:=[^\]]*)?)\])/;

/** Encounter.cs:90 —— WPF 的 "#" + 值。8 位在 WPF 是 AARRGGBB、在 CSS 是 RRGGBBAA，这里对调。 */
function cssColor(value: string): string {
  return value.length === 8 ? `#${value.slice(2)}${value.slice(0, 2)}` : `#${value}`;
}

/** Encounter.cs:93 —— &bl; / &br; / &amp; 三个转义，按此顺序替换。 */
function unescapeMarkup(text: string): string {
  return text.replace(/&bl;/g, "[").replace(/&br;/g, "]").replace(/&amp;/g, "&");
}

/** 把 Encounter.cs:85-109 的 split + 逐 token 分支搬成一次扫描。 */
export function parseScene(markup: string): SceneRun[] {
  const runs: SceneRun[] = [];
  let color: string | undefined;
  let shake = false;
  let ref: string | undefined;
  for (const token of markup.split(TOKEN)) {
    if (token === "[shake]") {
      shake = true;
    } else if (token === "[/shake]") {
      shake = false;
    } else if (token.startsWith("[ref=")) {
      ref = token.slice(5, -1);
    } else if (token === "[/ref]") {
      ref = undefined;
    } else if (token.startsWith("[color=")) {
      color = cssColor(token.slice(7, -1));
    } else if (token === "[/color]") {
      color = undefined;
    } else if (token && token !== "[u]" && token !== "[/u]") {
      runs.push({ text: unescapeMarkup(token), color, shake, ref });
    }
  }
  return runs;
}

/** Briefing.cs:10-15 / Encounter.cs 的 Field()：对象取 zhCN，空则 enUS；其余转字符串。 */
export function field(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "object") {
    const entry = value as Record<string, unknown>;
    const zh = field(entry.zhCN);
    return zh.length > 0 ? zh : field(entry.enUS);
  }
  return String(value);
}

/** Encounter.cs:137 / Briefing.cs:23 / RewardCards.cs:26 —— dockRace → CommandSkin 前缀。 */
export function skinPrefix(race: string | undefined): "terran" | "protoss" | "swarm" {
  if (race === "protoss") return "protoss";
  if (race === "zerg" || race === "swarm") return "swarm";
  return "terran";
}

/** Market.cs:75 RankColor —— 品级色板。 */
export function rankColor(quality: number): string {
  switch (quality) {
    case 0:
    case 8:
      return "#F5DEB3"; // Wheat
    case 6:
      return "#40E0D0"; // Turquoise
    case 7:
      return "#9ACD32"; // YellowGreen
    case 2:
      return "#90EE90"; // LightGreen
    case 3:
      return "#00BFFF"; // DeepSkyBlue
    case 4:
      return "#DA70D6"; // Orchid
    case 5:
      return "#FFD700"; // Gold
    default:
      return "#C0C0C0"; // Silver
  }
}

/**
 * Market.cs:79-91 ItemArt 的路径推断：http(s) 图标落到 icons/<文件名>，否则 assets/<field>。
 * shortcut: 只试 WPF 三个候选里的前两个（assets/ 与 assets/icons/），缺失由 AssetImage 兜底成占位。
 */
export function itemArt(icon: string): string {
  if (/^https?:/i.test(icon)) return `assets/icons/${icon.split("/").pop() ?? ""}`;
  return runtimeAssetPath(icon) ?? `assets/${icon}`;
}
