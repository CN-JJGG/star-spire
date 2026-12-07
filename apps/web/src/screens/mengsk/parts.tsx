import { makeStyles, mergeClasses } from "@fluentui/react-components";
import { useState, type CSSProperties, type ReactNode } from "react";
import type { Json } from "../../protocol/frames";
import { deck } from "../../audio";
import { AssetImage, CommandSkin, FactionButton as UiFactionButton } from "../../ui";

/**
 * 蒙斯克屏的共用件。
 *
 * 帧字段全部照 Backend/slay_mengsk_statecraft.py:1547-1711 的 ui_snapshot() 读；这里只做宽容读取
 * （缺字段当 0/""），避免半帧白屏 —— 与 BridgeWindow.xaml.cs 的 Field() 同义。
 *
 * SectionHeader / FacilityFrame / TwoPaneWorkspace 照 Facility.cs:117-162，
 * ItemIcon / RankColor 照 Market.cs:75-125；两者都是 Facility 与 Mengsk 屏共用的成员函数，
 * 本仓库 src/ui 未导出，故先落在这里（已报 lead 建议提到 src/ui）。
 */

export type Obj = { [key: string]: Json };

export const obj = (v: Json | undefined): Obj =>
  v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
export const arr = (v: Json | undefined): Json[] => (Array.isArray(v) ? v : []);
export const rows = (v: Json | undefined): Obj[] => arr(v).map(obj);
export const str = (o: Obj, k: string): string => (typeof o[k] === "string" ? (o[k] as string) : "");
export const num = (o: Obj, k: string): number => (typeof o[k] === "number" ? (o[k] as number) : 0);
export const bool = (o: Obj, k: string): boolean => o[k] === true;
export const has = (v: Json | undefined): boolean => Object.keys(obj(v)).length > 0;

/** MengskStatecraft.cs:38 —— 蒙斯克屏强调色 #F28068。 */
export const ACCENT = "#F28068";

/** WPF 命名色，取 System.Windows.Media.Brushes 的字面值（MengskStatecraft.cs 里大量直接用）。 */
export const C = {
  aliceBlue: "#F0F8FF",
  gainsboro: "#DCDCDC",
  lightSteelBlue: "#B0C4DE",
  lightSlateGray: "#778899",
  lightCyan: "#E0FFFF",
  slateGray: "#708090",
  gold: "#FFD700",
  orange: "#FFA500",
  wheat: "#F5DEB3",
} as const;

/** MengskStatecraft.cs:16-34 —— HexBrush：6 位十六进制才认，其余回落。 */
export function hexColor(value: string, fallback: string): string {
  const clean = value.trim().replace(/^#/, "");
  return /^[0-9a-fA-F]{6}$/.test(clean) ? `#${clean}` : fallback;
}

/** Market.cs:75 —— 品质色（0/8 麦黄、6 绿松石、7 黄绿、2 浅绿、3 深天蓝、4 兰紫、5 金、其余银）。 */
export function rankColor(quality: number): string {
  switch (quality) {
    case 0:
    case 8:
      return C.wheat;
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
      return C.gold;
    default:
      return "#C0C0C0";
  }
}

/* ───────────── SectionHeader —— Facility.cs:117-136 ───────────── */

const useHeader = makeStyles({
  /** DockPanel：标签右停靠，标题吃满剩余宽度（不是 flex 的 gap 间距） */
  row: { display: "flex", alignItems: "center", margin: "6px 2px 8px" },
  /** Facility.cs:134 —— FontSize 17.5 · Bold · 无 TextWrapping：一行到底，不撑成两行高 */
  title: { fontSize: "17.5px", fontWeight: 700, flex: 1, minWidth: 0, lineHeight: "normal", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  /** Border 1px accent · CornerRadius 3 · Padding 8,2 · FontSize 11.5 · LightSteelBlue */
  tag: {
    marginLeft: "auto",
    flexShrink: 0,
    border: "1px solid",
    borderRadius: "3px",
    padding: "2px 8px",
    fontSize: "11.5px",
    color: C.lightSteelBlue,
    background: "rgba(200,220,255,0.157)",
    whiteSpace: "nowrap",
  },
});

export function SectionHeader({ title, accent, subtitle }: { title: string; accent: string; subtitle?: string }) {
  const s = useHeader();
  return (
    <div className={s.row}>
      <span className={s.title} style={{ color: accent }}>
        {title}
      </span>
      {subtitle ? (
        <span className={s.tag} style={{ borderColor: accent }}>
          {subtitle}
        </span>
      ) : null}
    </div>
  );
}

/* ───────────── FacilityFrame —— Facility.cs:138-149 ───────────── */

const useFrame = makeStyles({
  /** Margin 4 */
  card: { position: "relative", margin: "4px" },
  /** stripe：Width 3 · Margin 4,6,0,6 · CornerRadius 1.5 */
  stripe: { position: "absolute", left: "4px", top: "6px", bottom: "6px", width: "3px", borderRadius: "1.5px" },
  /** Border Padding = stripe ? 14,10,12,10 : 12,10,12,10 */
  /* 卡片 96×96 贴图会被行高撑高时内容按父高铺开（WPF 里 Border 里的 StackPanel 是 Stretch） */
  content: { position: "relative", display: "flex", flexDirection: "column", flex: 1, minWidth: 0 },
});

export function FacilityFrame({
  children,
  stripe,
  style,
}: {
  children: ReactNode;
  stripe?: string;
  style?: CSSProperties;
}) {
  const s = useFrame();
  const [hover, setHover] = useState(false);
  return (
    <div
      className={s.card}
      style={style}
      onMouseEnter={() => {
        setHover(true);
        deck.click("Hover"); // Facility.cs:146 —— 卡片悬停额外播 Hover
      }}
      onMouseLeave={() => setHover(false)}
    >
      {/* 卡底 = CommandSkin（absolute + inset:0；自然尺寸由 CommandSkin 自己量，同 ui 的 PanelFrame） */}
      <CommandSkin state={hover ? "dominion-card-hover" : "dominion-card"} />
      {stripe ? <span className={s.stripe} style={{ background: stripe }} /> : null}
      <div className={s.content} style={{ padding: `10px 12px 10px ${stripe ? 14 : 12}px` }}>
        {children}
      </div>
    </div>
  );
}

/* ───────────── TwoPaneWorkspace —— Facility.cs:151-162 ───────────── */

export function TwoPaneWorkspace({
  left,
  right,
  leftStars = 3.8,
  rightStars = 6.2,
}: {
  left: ReactNode;
  right: ReactNode;
  leftStars?: number;
  rightStars?: number;
}) {
  /** Grid 两列 + 12px 分隔列；Margin 0,4,0,4 */
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `${leftStars}fr 12px ${rightStars}fr`,
        alignItems: "start",
        margin: "4px 0",
      }}
    >
      <div>{left}</div>
      <div />
      <div>{right}</div>
    </div>
  );
}

/* ───────────── ItemIcon —— Market.cs:115-125（图集缺失由 AssetImage 兜底） ───────────── */

export function ItemIcon({
  icon,
  quality,
  size,
  owned = true,
}: {
  icon: string;
  quality: number;
  size: number;
  owned?: boolean;
}) {
  return (
    <span
      style={{
        width: size,
        height: size,
        margin: "3px",
        border: `1.5px solid ${owned ? rankColor(quality) : "#4A6274"}`,
        background: "#0B141D",
        borderRadius: "2px",
        opacity: owned ? 1 : 0.62,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0,
        overflow: "hidden",
      }}
    >
      {/* Market.cs:123-124 —— Image 不给尺寸，占满内容区（size-3，1.5px 边 + 3px 外边距） */}
      <AssetImage path={icon ? `assets/${icon}` : ""} width={size - 3} height={size - 3} fit="contain" />
    </span>
  );
}

/* ───────────── FactionButton —— Facility.cs:42-87 ───────────── */

const useFaction = makeStyles({
  disabled: { opacity: 0.45, cursor: "default" },
});

/**
 * Facility.cs:76-87 —— FactionButton：`<prefix>-btn-up` / `-btn-over` 皮肤，MinHeight 31 · Padding 10,4 ·
 * 半粗 · AliceBlue；禁用时整钮 Opacity 0.45。
 * 壳与皮肤层走 src/ui 的 FactionButton（定位语义只有一份：ui/Skin.tsx + styles/base.css「皮肤层定位语义」）。
 */
export function FactionButton({
  children,
  onClick,
  disabled = false,
  prefix = "dominion",
  skinUp,
  skinOver,
  style,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
  prefix?: string;
  /** 覆盖皮肤（默认 <prefix>-btn-up/-over）；默认 WPF Button 传 "up"/"over"（BridgeWindow.xaml:13-14）。 */
  skinUp?: string;
  skinOver?: string;
  style?: CSSProperties;
}) {
  const s = useFaction();
  const [hover, setHover] = useState(false);
  return (
    <UiFactionButton
      skin={hover && !disabled ? (skinOver ?? `${prefix}-btn-over`) : (skinUp ?? `${prefix}-btn-up`)}
      disabled={disabled}
      /* BridgeWindow.xaml.cs:34-36 —— 面板里的按钮一律 Push；:38-40 启用中悬停播 Hover。
         悬停态字色由下面的 color 给（skin 只换底板）；Push/Hover 音仍按基线播 */
      onClickCapture={() => deck.click("Push")}
      onClick={onClick}
      onMouseEnter={() => {
        setHover(true);
        deck.click("Hover");
      }}
      onMouseLeave={() => setHover(false)}
      className={mergeClasses(disabled ? s.disabled : undefined)}
      style={{
        /* :59 悬停 Foreground 转白 */
        color: hover ? "#FFFFFF" : "#F0F8FF",
        cursor: disabled ? "default" : "pointer",
        ...style,
      }}
      /* Facility.cs:52 —— 内容 Margin 8,3 */
      contentStyle={{ margin: "3px 8px", whiteSpace: "nowrap", position: "relative" }}
    >
      {children}
    </UiFactionButton>
  );
}
/* ───────────── 九档分段条的分段钮 —— MengskStatecraft.cs:329-379 ───────────── */

const useSeg = makeStyles({
  /** UniformGrid 的一格：9 等分、高 32、除首格外左边距 2 */
  seg: {
    flex: 1,
    minWidth: 0,
    padding: 0,
    height: "32px",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    marginLeft: "2px",
    borderRadius: "2.5px",
    fontSize: "13px",
    fontWeight: 600,
    cursor: "pointer",
  },
  /** 376-368 —— IsEnabled=False 只有一个 Opacity Setter，悬停触发照样生效 */
  off: { opacity: 0.45, cursor: "default" },
  first: { marginLeft: 0 },
});

/**
 * MengskStatecraft.cs:331-378 —— 9 档预算条的一格：5 档为中性中心（青色），<5 偏红、>5 偏黄；
 * 选中态用 2px 亮边，悬停转白，禁用半透明 0.45。
 * 不用 NodeButton：贴皮按钮的底图是绝对定位的，文字会被挤到旁边而不是居中。
 */
export function SegButton({
  level,
  selected,
  center,
  disabled,
  first,
  onClick,
}: {
  level: number;
  selected: boolean;
  center: boolean;
  disabled: boolean;
  first: boolean;
  onClick: () => void;
}) {
  const s = useSeg();
  const [hover, setHover] = useState(false);
  const bg = selected
    ? center
      ? "#2A6C92"
      : level < 5
        ? "#9C4836"
        : "#B07A2A"
    : center
      ? "#122A3C"
      : "#0B1824";
  const border = selected
    ? center
      ? "#91E8FF"
      : "#FFDA84"
    : center
      ? "#528EB2"
      : "#304C62";
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      className={mergeClasses(s.seg, disabled && s.off, first && s.first)}
      style={{
        background: bg,
        /* 363-368 —— 悬停白边与禁用透明度同时生效 */
        border: `${selected ? 2 : 1}px solid ${hover ? "#FFFFFF" : border}`,
        color: selected ? "#FFFFFF" : center ? C.lightCyan : "#C0C0C0",
        fontWeight: selected || center ? 700 : 600,
      }}
    >
      {level}
    </button>
  );
}

