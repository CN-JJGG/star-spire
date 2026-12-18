/**
 * 进化腔自用小件 —— 只补 ui/commander 没有对应形状的那几样：
 * 品质药丸、费用胶囊、图标框、窄窗的单位下拉。
 * 颜色与尺寸只走 styles/commander.css 的 --ck-* 令牌与 ck-* 类；品质色取共用层的 rankColor。
 * 图集路径仍走 assetPath（腔内快照的 icon 相对 slay_assets），不碰图标解析逻辑。
 */
import type { CSSProperties } from "react";
import { AssetImage } from "../../ui";
import { rankColor } from "../../ui/commander";
import type { Unit } from "./types";
import "./primal.css";

/** PrimalChamber.xaml.cs:54-56 —— 矿物 / 瓦斯 / 补给图标（Theme/Blizzard/Primal）。 */
export const MINERAL_ICON = "theme/Blizzard/Primal/icon_mineral_nobg.png";
export const GAS_ICON = "theme/Blizzard/Primal/icon_gas_zerg.png";
export const SUPPLY_ICON = "theme/Blizzard/Primal/icon_supply_zerg.png";

/** CSS 自定义属性塞进 style 时 TS 不认，统一次断言。 */
export const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/**
 * 图集容错（PORT-CONTRACT §7.1）：快照里的 icon 相对 slay_assets，
 * 前端落到 public/assets/；theme/ 开头的原样用。
 */
export function assetPath(icon?: string | null): string {
  if (!icon) return "";
  // Keep the packaged filenames intact on case-sensitive asset servers.
  icon = icon.replace(/btn-unit-zerg-primalzergling\.png$/i, "btn-unit-Zerg-PrimalZergling.png")
             .replace(/btn-unit-zerg-primalhydralisk\.png$/i, "btn-unit-Zerg-PrimalHydralisk.png");
  if (icon.startsWith("slay_assets/")) return "assets/" + icon.slice("slay_assets/".length);
  if (icon.startsWith("assets/") || icon.startsWith("theme/")) return icon;
  return "assets/" + icon.replace(/^[/]+/, "");
}

/** PrimalChamber.xaml.cs:70-77 QualityLabel —— 腔内品质名（与设施货架的 rankName 是两套词）。 */
export function qualityLabel(q: number): string {
  if (q === 2) return "精良";
  if (q === 3) return "稀有";
  if (q === 4) return "原始";
  if (q >= 5) return "至高";
  return "普通";
}

/** PrimalChamber.xaml.cs:181-189 PillBadge —— 共用 Chip 的壳，描边与文字取品质色 / 状态色。 */
export function Pill({ text, color = "var(--ck-ok)", title }: { text: string; color?: string; title?: string }) {
  return (
    <span className="ck-chip" title={title} style={{ color, borderColor: color }}>
      {text}
    </span>
  );
}

/** PrimalChamber.xaml.cs:173-179 CostPill —— 图标 14 + 文字 12。 */
export function CostPill({ icon, text, color }: { icon: string; text: string; color?: string }) {
  return (
    <span className="pm-cost" style={color ? { color } : undefined}>
      <AssetImage path={icon} width={14} height={14} fit="contain" />
      <span>{text}</span>
    </span>
  );
}

/** 品质描边的图标框（ck-icon）+ 腔内自己的图集路径；没图就只画空框。 */
export function IconBox({ icon, quality, size = 44 }: { icon?: string | null; quality: number; size?: number }) {
  const path = assetPath(icon);
  return (
    <span className="ck-icon" style={vars({ width: size, height: size, "--ck-rank": rankColor(quality) })}>
      {path ? <AssetImage path={path} fit="contain" /> : null}
    </span>
  );
}

/** 窄窗的单位下拉（PrimalChamber.xaml:139 的 ComboBox）。 */
export function UnitSelect({ units, unitId, onUnit }: { units: Unit[]; unitId: string; onUnit: (id: string) => void }) {
  return (
    <select
      aria-label="选择单位"
      value={unitId}
      onChange={(e) => onUnit(e.target.value)}
      style={{
        maxWidth: 220,
        minWidth: 148,
        padding: "6px 10px",
        borderRadius: "var(--ck-radius)",
        border: "1px solid var(--ck-line-strong)",
        background: "var(--ck-surface-2)",
        color: "var(--ck-fg)",
        font: "inherit",
        fontSize: "var(--ss-type-body)",
      }}
    >
      {units.map((u) => (
        <option key={u.id} value={u.id} style={{ background: "var(--ck-surface-2)", color: "var(--ck-fg)" }}>
          {u.name + (u.unlocked ? "" : " · 未解锁")}
        </option>
      ))}
    </select>
  );
}
