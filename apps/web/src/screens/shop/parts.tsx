import { makeStyles, Tooltip } from "@fluentui/react-components";
import type { ReactElement } from "react";
import { AssetImage } from "../../ui";

/* ───────────── Market.cs:75-76 品质表 ───────────── */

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

/** Market.cs:75 —— RankColor：品质 → 颜色（WPF Brushes 的等价 CSS 颜色名）。 */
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
 * 取文件名落到 public/assets/icons 或 public/assets/effects；找不到时由 AssetImage 兜底（PORT-CONTRACT §7.1）。
 */
export function itemArt(icon: string | null | undefined): string {
  if (!icon) return "";
  const path = icon.replace(/\\/g, "/");
  const name = path.slice(path.lastIndexOf("/") + 1);
  if (/^https?:\/\//.test(path)) return `assets/icons/${name}`;
  return `assets/${/\/effects\//.test(path) ? "effects" : "icons"}/${name}`;
}

const useIcon = makeStyles({
  /** Market.cs:115-125 —— ItemIcon：BorderThickness 1.5 · Background #0B141D · CornerRadius 2 · 内 Margin 3 */
  frame: {
    display: "inline-flex",
    flexShrink: 0,
    // Market.cs:123 —— Border Margin 3 在 Width/Height 之外：占位是 size+6，图区是 size-9
    margin: "3px",
    padding: "3px",
    background: "#0b141d",
    border: "1.5px solid",
    borderRadius: "2px",
  },
});

/** Market.cs:115-125 —— 物品图标；未获得时描边固定 #4A6274、整体 opacity .62。 */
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
      style={{ width: size, height: size, borderColor: owned ? rankColor(quality) : "#4a6274", opacity: owned ? 1 : 0.62 }}
    >
      <AssetImage path={itemArt(icon)} width="100%" height="100%" fit="contain" />
    </span>
  );
}

/* ───────────── Bag.cs:56-59 单位说明四色 ───────────── */

const useUnit = makeStyles({
  intro: { color: "#e4effa" },                     // Bag.cs:56 UnitIntroBrush
  quip: { color: "#e6c88e", fontStyle: "italic" }, // Bag.cs:57 UnitQuipBrush
  roleTag: { color: "#5ccaf5", fontWeight: 600 },  // Bag.cs:58 UnitRoleTagBrush
  role: { color: "#91e6ff", fontWeight: 600 },     // Bag.cs:59 UnitRoleBrush
});

/**
 * Bag.cs:61-78 —— AppendUnitInlines：说明里最后一行以「定位：」开头就按三段排版
 * （简介 / 台词 / 定位），卡片的 compact 形态省掉台词。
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
  /** Market.cs:127 —— ToolTip 正文 MaxWidth 360 · LineHeight 20（Margins 8,6 由 ItemTip 的外框给） */
  root: { display: "block", maxWidth: "360px", lineHeight: "20px" },
  /** Market.cs:128 —— 名字 14.5 SemiBold 白 */
  name: { fontSize: "14.5px", fontWeight: 600, color: "#ffffff" },
  /** Market.cs:129 —— 「　·　品质名」12.5 SemiBold，颜色取品质色 */
  rank: { fontSize: "12.5px", fontWeight: 600 },
});

/** Market.cs:126-132 —— ItemTip 的正文。 */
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
      <UnitDetail detail={detail} size={13} compact={false} lineHeight={20} />
    </span>
  );
}

const useItemTip = makeStyles({
  /** Market.cs:126-132 —— Background #081823 · Border 品质色 · 正文 Margin 8,6 · MaxWidth 360 · LineHeight 20 */
  box: {
    background: "#081823",
    color: "#ffffff",
    padding: "6px 8px",
    maxWidth: "360px",
    lineHeight: "20px",
  },
});

/**
 * Market.cs:126-132 —— ItemTip：**不走** GameTipStyle（xaml:3-10）那套 tooltip 皮肤，
 * 就是一张按品质色描边、#081823 底的普通浮窗。
 */
export function ItemTip({
  name,
  detail,
  quality,
  children,
}: {
  name: string;
  detail: string;
  quality: number;
  children: ReactElement;
}) {
  const s = useItemTip();
  return (
    <Tooltip
      relationship="description"
      withArrow={false}
      content={
        <div className={s.box} style={{ border: `1px solid ${rankColor(quality)}` }}>
          <ItemTipContent name={name} detail={detail} quality={quality} />
        </div>
      }
    >
      {children}
    </Tooltip>
  );
}
