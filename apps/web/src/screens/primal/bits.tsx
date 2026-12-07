/**
 * 进化腔共用小件 —— 每一条尺寸/颜色都指回源码行。
 * 只有真正在 XAML 里被复用、而 src/ui 的 24 个控件里没有对应物的东西才放这里：
 * ChamberButton（PrimalChamber.xaml:43 默认 Button 样式）、PrimalPrimary（:61）、
 * PillBadge / CostPill / Heading / Text（PrimalChamber.xaml.cs:159-189 的工厂函数）、Meter。
 */
import { Button, makeStyles, mergeClasses, type ButtonProps } from "@fluentui/react-components";
import type { CSSProperties, ReactNode } from "react";
import { AssetImage, SkinStack } from "../../ui";

/** PrimalChamber.xaml:5-8 的颜色资源。 */
export const ACCENT = "var(--ss-primal-mint)";
export const JADE = "var(--ss-primal-jade)";
export const QUIET = "var(--ss-primal-quiet)";
export const PANEL_DARK = "var(--ss-primal-panel-dark)";

/** PrimalChamber.xaml.cs:54-56 —— 矿物 / 瓦斯 / 补给图标（Theme/Blizzard/Primal）。 */
export const MINERAL_ICON = "theme/Blizzard/Primal/icon_mineral_nobg.png";
export const GAS_ICON = "theme/Blizzard/Primal/icon_gas_zerg.png";
export const SUPPLY_ICON = "theme/Blizzard/Primal/icon_supply_zerg.png";

/** PrimalChamber.xaml.cs:28 BarTrack = #203228（核心卡进度条底）。 */
export const BAR_TRACK = "#203228";
/** PrimalChamber.xaml:116 CapacityBar 的底 #23372C。 */
export const MAST_TRACK = "#23372C";

/**
 * 图集容错（PORT-CONTRACT §7.1）：快照里的 icon 相对 slay_assets，
 * 前端落到 public/assets/；theme/ 开头的原样用。
 */
export function assetPath(icon?: string | null): string {
  if (!icon) return "";
  if (icon.startsWith("slay_assets/")) return "assets/" + icon.slice("slay_assets/".length);
  if (icon.startsWith("assets/") || icon.startsWith("theme/")) return icon;
  return "assets/" + icon.replace(/^[/]+/, "");
}

/** PrimalChamber.xaml.cs:60-68 QualityBrush —— 品质色。 */
export function qualityColor(q: number): string {
  if (q === 2) return "#4fd6a4";
  if (q === 3) return "#59baff";
  if (q === 4) return "#f3bd4f";
  if (q >= 5) return "#e284fc";
  return "#76a480";
}

/** PrimalChamber.xaml.cs:70-77 QualityLabel。 */
export function qualityLabel(q: number): string {
  if (q === 2) return "精良";
  if (q === 3) return "稀有";
  if (q === 4) return "原始";
  if (q >= 5) return "至高";
  return "普通";
}

const useButton = makeStyles({
  /** PrimalChamber.xaml:43-53 —— Foreground #E3EFE4 · MinHeight 32 · Margin 0,2,5,2 · Padding 12,5 */
  root: {
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    minWidth: 0, // 源码没有 Width/MinWidth，宽度=内容+内边距；Fluent 默认 96px 下限会撑宽
    minHeight: "32px",
    margin: "2px 5px 2px 0",
    padding: "5px 12px",
    border: "none",
    borderRadius: 0,
    background: "transparent",
    color: "#e3efe4",
    fontFamily: "var(--ss-font)",
    fontSize: "var(--ss-font-size)",
    fontWeight: 400,
    ":hover": { color: "#ffffff" },
    ":disabled": { opacity: 0.42 },
  },
  label: { position: "relative" },
  /** PrimalChamber.xaml:52 —— Border Tint：1px 透明边 · CornerRadius 3 · Opacity .35
   *  PrimalChamber.xaml:56 —— IsKeyboardFocused：#F0CE86 · Opacity .9（由 :focus-visible 触发） */
  tint: {
    position: "absolute",
    inset: 0,
    border: "1px solid transparent",
    borderRadius: "3px",
    opacity: 0.35,
    pointerEvents: "none",
    ":focus-visible &": { border: "1px solid #f0ce86", opacity: 0.9 },
  },
});

/** PrimalChamber.xaml:43 —— 腔内的默认 Button 样式（primal-btn-* 九宫格 + 透明 tint）。 */
export function ChamberButton({ children, style, className, ...props }: ButtonProps) {
  const s = useButton();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, className)}
      style={style}
      data-disabled={props.disabled ? "" : undefined}
    >
      <SkinStack up="primal-btn-up" over="primal-btn-over" down="primal-btn-down" />
      <span className={s.tint} />
      <span className={s.label}>{children}</span>
    </Button>
  );
}

const usePrimary = makeStyles({
  /** PrimalChamber.xaml:61-68 —— Foreground #FFF5DB · SemiBold · 居中内容 */
  root: {
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    minWidth: 0, // 同 ChamberButton：不受 Fluent 96px 下限约束
    minHeight: "32px",
    margin: "2px 5px 2px 0",
    padding: "5px 12px",
    border: "none",
    borderRadius: 0,
    background: "transparent",
    color: "#fff5db",
    fontFamily: "var(--ss-font)",
    fontSize: "var(--ss-font-size)",
    fontWeight: 600,
    ":hover": { color: "#ffffff" },
    ":disabled": { opacity: 0.4 },
  },
  label: { position: "relative" },
});

/** PrimalChamber.xaml:61 —— 确认改造（primal-btn-primary-* 九宫格）。 */
export function PrimalPrimary({ children, style, className, ...props }: ButtonProps) {
  const s = usePrimary();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, className)}
      style={style}
      data-disabled={props.disabled ? "" : undefined}
    >
      <SkinStack up="primal-btn-primary-up" over="primal-btn-primary-over" down="primal-btn-down" />
      <span className={s.label}>{children}</span>
    </Button>
  );
}

/** PrimalChamber.xaml:91-96 —— ScrollBar 宽 7 / thumb #4F775C 圆角 3；纵向 Auto、横向禁用。 */
export const useScrollSkin = makeStyles({
  root: {
    overflowY: "auto",
    overflowX: "hidden",
    scrollbarWidth: "thin",
    "::-webkit-scrollbar": { width: "7px" },
    "::-webkit-scrollbar-track": { background: "#0f1814" },
    "::-webkit-scrollbar-thumb": { background: "#4f775c", borderRadius: "3px" },
  },
});

/** PrimalChamber.xaml.cs:181-189 PillBadge —— CornerRadius 3 · 1px 边 · Padding 6,1 · FontSize 11.5。 */
export function PillBadge({ text, fg, title }: { text: string; fg: string; title?: string }) {
  return (
    <span
      title={title}
      style={{
        display: "inline-block",
        borderRadius: "3px",
        border: "1px solid " + fg,
        background: "rgba(80,140,105,0.157)", // 行 183：Color.FromArgb(40,80,140,105)
        padding: "1px 6px",
        margin: "2px 5px 2px 0",
        fontSize: "11.5px",
        color: fg,
      }}
    >
      {text}
    </span>
  );
}

/** PrimalChamber.xaml.cs:173-179 CostPill —— 图标 14、间距 4、右边距 10、文字 12。 */
export function CostPill({ icon, text, color }: { icon: string; text: string; color?: string }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", marginRight: "10px" }}>
      {icon ? <AssetImage path={icon} width={14} height={14} fit="contain" style={{ marginRight: "4px" }} /> : null}
      <span style={{ fontSize: "12px", color: color ?? QUIET }}>{text}</span>
    </span>
  );
}

/** PrimalChamber.xaml.cs:159-162 Text —— 换行、Margin 0,1,0,2、默认 AliceBlue。 */
export function Line({
  children,
  size = 13.5,
  color,
  style,
}: {
  children: ReactNode;
  size?: number;
  color?: string;
  style?: CSSProperties;
}) {
  return (
    <span
      style={{
        display: "block",
        fontSize: size + "px",
        lineHeight: 1.4,
        whiteSpace: "pre-wrap",
        wordBreak: "break-word",
        margin: "1px 0 2px",
        color: color ?? "#f0f8ff",
        ...style,
      }}
    >
      {children}
    </span>
  );
}

/** PrimalChamber.xaml.cs:376-390 Heading —— 标题 14.5 SemiBold Accent，右侧可选徽章。 */
export function Heading({ title, badge }: { title: string; badge?: string }) {
  return (
    <div style={{ display: "flex", alignItems: "center", margin: "10px 0 5px" }}>
      <span style={{ order: 1, fontSize: "14.5px", fontWeight: 600, color: ACCENT }}>{title}</span>
      {badge ? (
        <span style={{ order: 2, marginLeft: "auto" }}>
          <PillBadge text={badge} fg={JADE} />
        </span>
      ) : null}
    </div>
  );
}

/**
 * 进度条（PrimalChamber.xaml:116 CapacityBar / PrimalChamber.xaml.cs:449 器官预算条）。
 * 不是交互控件，所以不走控件层；颜色与尺寸 1:1。
 */
export function Meter({
  value,
  max,
  width,
  height = 5,
  track = BAR_TRACK,
  fill = JADE,
}: {
  value: number;
  max: number;
  width?: number;
  height?: number;
  track?: string;
  fill?: string;
}) {
  const pct = max > 0 ? Math.min(1, Math.max(0, value / max)) * 100 : 0;
  return (
    <span
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={value}
      style={{ position: "relative", display: "block", width: width ?? "100%", height, background: track, borderRadius: 0 }}
    >
      <span style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: pct + "%", background: fill }} />
    </span>
  );
}
