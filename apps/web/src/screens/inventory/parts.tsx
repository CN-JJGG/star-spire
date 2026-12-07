import { makeStyles } from "@fluentui/react-components";
import { AssetImage } from "../../ui";

/*
 * 品质表与物品图标在两屏都要用（Market.cs:75-76 / 75-91、Bag.cs:110 / 116）。
 * 屏幕之间不互相 import（screens/routes.tsx 的约定），所以这张表在 shop/ 与 inventory/ 各留一份。
 */

const RANK_COLOR: Record<number, string> = {
  0: "wheat",
  2: "lightgreen",
  3: "deepskyblue",
  4: "orchid",
  5: "gold",
  6: "turquoise",
  7: "yellowgreen",
  8: "wheat",
};

/** Market.cs:75 —— RankColor（WPF Brushes 的等价 CSS 颜色名）。 */
export const rankColor = (quality: number): string => RANK_COLOR[quality] ?? "silver";

const RANK_NAME: Record<number, string> = {
  0: "初始",
  2: "精良",
  3: "稀有",
  4: "史诗",
  5: "传说",
  6: "单位遗物",
  7: "事件遗物",
  8: "指挥官遗物",
};

/** Market.cs:76 —— RankName。 */
export const rankName = (quality: number): string => RANK_NAME[quality] ?? "普通";

/**
 * Market.cs:79-91 —— ItemArt：后端（inventory.py:10 local_item_icon）给的是本机绝对路径，
 * 取文件名落到 public/assets/icons 或 public/assets/effects；找不到由 AssetImage 兜底（§7.1）。
 */
export function itemArt(icon: string | null | undefined): string {
  if (!icon) return "";
  const path = icon.replace(/\\/g, "/");
  const name = path.slice(path.lastIndexOf("/") + 1);
  if (/^https?:\/\//.test(path)) return "assets/icons/" + name;
  return "assets/" + (/\/effects\//.test(path) ? "effects" : "icons") + "/" + name;
}

const useIcon = makeStyles({
  /** Market.cs:115-125 —— ItemIcon：Width/Height=size · Margin 3（外扩）· BorderThickness 1.5 · Background #0B141D · CornerRadius 2 */
  frame: {
    display: "inline-flex",
    flexShrink: 0,
    margin: "3px",
    background: "#0b141d",
    border: "1.5px solid",
    borderRadius: "2px",
  },
});

/** Market.cs:115-125 —— 物品图标；未获得时描边固定 #4A6274、opacity .62。 */
export function ItemIcon({
  icon,
  quality,
  size,
  owned = true,
}: {
  icon?: string | null;
  quality: number;
  size: number;
  owned?: boolean;
}) {
  const s = useIcon();
  return (
    <span
      className={s.frame}
      style={{
        width: size,
        height: size,
        borderColor: owned ? rankColor(quality) : "#4a6274",
        // Market.cs:123-124 —— 转灰只作用在位图上，边框色是后面另设的固定 #4A6274；整框再做 .62
        filter: owned ? undefined : "grayscale(1)",
        opacity: owned ? 1 : 0.62,
      }}
    >
      <AssetImage path={itemArt(icon)} width="100%" height="100%" fit="contain" />
    </span>
  );
}

const useUnit = makeStyles({
  intro: { color: "#e4effa" },                     // Bag.cs:56 UnitIntroBrush
  quip: { color: "#e6c88e", fontStyle: "italic" }, // Bag.cs:57 UnitQuipBrush
  roleTag: { color: "#5ccaf5", fontWeight: 600 },  // Bag.cs:58 UnitRoleTagBrush
  role: { color: "#91e6ff", fontWeight: 600 },     // Bag.cs:59 UnitRoleBrush
});

/**
 * Bag.cs:61-78 —— AppendUnitInlines：说明最后一行以「定位：」开头就按三段排版
 * （简介 / 台词 / 定位），卡片用 compact 形态省掉台词。
 */
export function UnitDetail({
  detail,
  size,
  compact = false,
  lineHeight,
}: {
  detail?: string | null;
  size: number;
  compact?: boolean;
  lineHeight?: number | string;
}) {
  const s = useUnit();
  if (!detail) return null;
  const lines = detail.split("\n");
  const structured = lines.length >= 3 && (lines.at(-1) ?? "").startsWith("定位：");
  const small = Math.max(11.5, size - 0.5); // Bag.cs:73-77
  if (!structured) {
    return (
      <span className={s.intro} style={{ display: "block", whiteSpace: "pre-wrap", fontSize: size, lineHeight }}>
        {detail}
      </span>
    );
  }
  const role = (lines.at(-1) ?? "").slice("定位：".length);
  return (
    <span style={{ display: "block", whiteSpace: "pre-wrap", lineHeight }}>
      <span className={s.intro} style={{ fontSize: size }}>{lines[0]}</span>
      {!compact && (
        <>
          <br />
          <span className={s.quip} style={{ fontSize: small }}>{lines.slice(1, -1).join("\n")}</span>
        </>
      )}
      <br />
      <span className={s.roleTag} style={{ fontSize: small }}>定位：</span>
      <span className={s.role} style={{ fontSize: small }}>{role}</span>
    </span>
  );
}

const useTip = makeStyles({
  /** Market.cs:127-128 —— ToolTip 正文 MaxWidth 360 · LineHeight 20 · Margin 8,6（外壳另有 Padding 17,12） */
  root: { display: "block", maxWidth: "360px", lineHeight: "20px", margin: "6px 8px" },
  /** Market.cs:128 —— 名字 14.5 SemiBold 白 */
  name: { fontSize: "14.5px", fontWeight: 600, color: "#ffffff" },
  /** Market.cs:129 —— 「　·　品质名」12.5 SemiBold */
  rank: { fontSize: "12.5px", fontWeight: 600 },
});

/** Market.cs:126-132 —— ItemTip 正文（外壳由 GameTooltip 提供）。 */
export function ItemTipContent({ name, detail, quality }: { name: string; detail: string; quality: number }) {
  const s = useTip();
  return (
    <span className={s.root}>
      <span className={s.name}>{name}</span>
      <span className={s.rank} style={{ color: rankColor(quality) }}>
        {"\u3000\u00b7\u3000"}
        {rankName(quality)}
      </span>
      <br />
      <UnitDetail detail={detail} size={13} compact={false} lineHeight="20px" />
    </span>
  );
}
