import { makeStyles, mergeClasses, type ButtonProps } from "@fluentui/react-components";
import { useState, type CSSProperties, type ReactNode } from "react";
import { deck } from "../../audio";
import { AssetImage, FactionButton as UiFactionButton, GameTooltip, SkinBox, type ActionProps } from "../../ui";
import type { Action } from "../../protocol/actions";
import type { KerriganFacilityFrame, StukovFacilityFrame } from "../../protocol/frames";
import type { FacilityShellFrame, QuoteRow } from "./types";

/**
 * 设施族公共件 —— 头部条、栏目标题、卡片框、两栏布局、加点面板、货架卡片。
 * 行号一律指 基线源代码/Desktop/Facility.cs；标了别的文件的才算例外。
 */

/* ───── 指挥官外观：Facility.cs:13-21 / 34-40 / 167-193 ───── */

export interface CommanderLook {
  title: string;
  owner: string;
  accent: string;
  prefix: string;
}

/** Facility.cs:13-21 FacilityTitle */
const TITLES: Record<string, string> = {
  dehaka: "原始进化腔",
  stukov: "斯托科夫进化腔",
  raynor: "佣兵事务所",
  kerrigan: "凯瑞甘进化腔",
  artanis: "光影议会",
  mengsk: "帝国指挥所",
};

/** Facility.cs:186-193 */
const OWNERS: Record<string, string> = {
  dehaka: "原始异虫 · 泽鲁斯演化系统",
  stukov: "被感染的元帅 · 亚历山大号生化实验室",
  mengsk: "泰伦帝国 · 克哈帝王御前指挥部",
  kerrigan: "刀锋女王 · 利维坦虫巢中枢",
  artanis: "达拉姆大主教 · 亚顿之矛战略议会",
  raynor: "雷诺游骑兵 · 休伯利安号军械库",
};

/** Facility.cs:167-174 —— 六个阵营的强调色；未列的是雷诺的 #7ECCF5 */
const ACCENTS: Record<string, string> = {
  dehaka: "#9ACD32",
  stukov: "#6CEBC6",
  mengsk: "#F57A66",
  kerrigan: "#DE92FA",
  artanis: "#76D4FF",
};

/** Facility.cs:34-40 FacilitySkinPrefix */
const PREFIXES: Record<string, string> = {
  kerrigan: "swarm",
  stukov: "infested",
  mengsk: "dominion",
  artanis: "protoss",
};

export function commanderLook(id: string): CommanderLook {
  return {
    title: TITLES[id] ?? "",
    owner: OWNERS[id] ?? OWNERS.raynor,
    accent: ACCENTS[id] ?? "#7ECCF5",
    prefix: PREFIXES[id] ?? "terran",
  };
}

/** Facility.cs:199 —— LinearGradientBrush(accent/7 → #050B12, 32°)；WPF 的 0° 向右，CSS 要 +90 */
export function panelGradient(accent: string): string {
  const n = parseInt(accent.slice(1), 16);
  const r = Math.floor(((n >> 16) & 255) / 7);
  const g = Math.floor(((n >> 8) & 255) / 7);
  const b = Math.floor((n & 255) / 7);
  return "linear-gradient(122deg, rgb(" + r + ", " + g + ", " + b + "), #050B12)";
}

/* ───── Market.cs:75-76 —— 品质色与品质名，Facility.cs 用的是同一张表 ───── */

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

/** Market.cs:77-78 CardText —— Wrap + Margin 3,2 */
export function CardText({ text, size, color, style }: { text: string; size: number; color: string; style?: CSSProperties }) {
  return (
    <span style={{ display: "block", margin: "2px 3px", fontSize: size, color, whiteSpace: "pre-wrap", lineHeight: 1.4, ...style }}>
      {text}
    </span>
  );
}

/** .NET 自定义格式 "+0.##;-0.##;0"（两段式时零落在第一段） */
export function signed(value: number, zero: string): string {
  const text = String(Math.round(Math.abs(value) * 100) / 100);
  if (value > 0) return "+" + text;
  if (value < 0) return "-" + text;
  return zero;
}

const useStyles = makeStyles({
  /* Facility.cs:117-136 SectionHeader */
  section: { display: "flex", alignItems: "center", margin: "6px 2px 8px" },
  sectionTag: {
    marginLeft: "auto",
    padding: "2px 8px",
    border: "1px solid",
    borderRadius: "3px",
    background: "rgba(200, 220, 255, 0.157)",
    fontSize: "11.5px",
    color: "#B0C4DE",
    whiteSpace: "nowrap",
  },
  sectionTitle: { fontSize: "17.5px", fontWeight: 700, lineHeight: 1.2 },

  /* Facility.cs:138-149 FacilityFrame */
  frame: { position: "relative", display: "flex", flexDirection: "column", height: "100%", margin: "4px" },
  frameStripe: { position: "absolute", left: "4px", top: "6px", bottom: "6px", width: "3px", borderRadius: "1.5px", pointerEvents: "none" },
  frameBody: { position: "relative", display: "flex", flex: 1, flexDirection: "column", minWidth: 0, padding: "10px 12px" },

  /* Facility.cs:438-480 货架卡片 */
  cards: { display: "grid", alignItems: "stretch" },
  offer: { display: "flex", flex: 1, flexDirection: "column" },
  offerInfo: { flex: 1, minWidth: 0 },
  offerHead: { display: "flex", alignItems: "center" },
  offerTitles: { display: "flex", flex: 1, flexDirection: "column", minWidth: 0, margin: "0 0 0 4px" },
  offerName: { fontSize: "14.5px", fontWeight: 600, color: "#F0F8FF", lineHeight: 1.25 },
  offerRank: { fontSize: "11.5px" },
  priceRow: { display: "inline-flex", alignItems: "center" },
  priceStatus: { fontWeight: 600, color: "#FFFFFF" },
  priceValue: { fontWeight: 600, color: "#F5DEB3" },

  /* Market.cs:115-125 ItemIcon —— Border Width/Height 就是 size（边框含在内），Margin 3，内图 Stretch=Uniform */
  itemIcon: { display: "inline-block", flexShrink: 0, boxSizing: "border-box", margin: "3px", border: "1.5px solid", borderRadius: "2px", background: "#0B141D", overflow: "hidden" },
  itemArt: { display: "block", width: "100%", height: "100%" },

  /* Facility.cs:151-162 TwoPaneWorkspace */
  twoPane: { display: "grid", alignItems: "start", margin: "4px 0" },
  pane: { display: "flex", flexDirection: "column", minWidth: 0 },

  /* Facility.cs:379-392 / 247-260 两枚阵营页签：UniformGrid 2 · Margin 4,2,4,10 · MaxWidth 520 */
  // WPF 里 MaxWidth 只是上限：HorizontalAlignment=Left 的元素取的是**期望尺寸**，
  // 所以 UniformGrid 两列各按内容宽（原版实测每枚约 130px），不是把 520 平均分。
  tabRow: { display: "grid", gridAutoFlow: "column", gridAutoColumns: "max-content", width: "fit-content", maxWidth: "520px", margin: "2px 4px 10px", alignSelf: "flex-start" },
  /** Facility.cs:76-85 FactionButton：MinHeight 31 · Padding 10,4 */
  tabButton: { minHeight: "31px", padding: "4px 10px", justifyContent: "center" },

  /* Facility.cs:482-535 BuildTraitsPane */
  traitsHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "12px" },
  traitsLevel: { display: "flex", flex: 1, flexDirection: "column", minWidth: 0, marginRight: "12px" },
  traitsRemain: { fontSize: "15px", fontWeight: 700 },
  traitTitleRow: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  traitName: { fontSize: "14.5px", fontWeight: 600, color: "#F0F8FF" },
  traitPoints: { fontSize: "13px", fontWeight: 700 },
  traitDelta: { display: "block", fontSize: "12.5px", margin: "4px 0 8px" },
  traitButtons: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px" },

  grid2: { display: "grid", gridTemplateColumns: "1fr 1fr" },
  grid3: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))" },

  /* Facility.cs:422-426 / 498 ProgressBar */
  progress: { position: "relative", width: "100%", overflow: "hidden" },
  progressFill: { position: "absolute", inset: 0 },
});

/** Facility.cs:42-87 FactionButton 本屏自己的两笔：选中字色、禁用只压暗。 */
const useFaction = makeStyles({
  /** Facility.cs:258 / 390 —— 选中的那枚页签写 Gold */
  selected: { color: "#FFD700" },
  /** Facility.cs:62-64 —— 禁用只压暗、不切 disabled 贴图（up 照常显示） */
  faded: { opacity: 0.45 },
});

/**
 * Facility.cs:42-87 FactionButton —— 贴图垫底、文字压在上面。
 *
 * 壳与皮肤层走 src/ui 的 FactionButton —— 定位语义只有一份（ui/Skin.tsx + styles/base.css「皮肤层定位语义」）。
 * 这里只剩本屏的两件事：选中态写字 Gold（Facility.cs:258/:390）、点击先播 Navigation（Facility.cs:251/:383）。
 */
export function FactionButton({
  prefix,
  selected,
  children,
  className,
  ...rest
}: ButtonProps & { prefix: string; selected?: boolean; children: ReactNode }) {
  const s = useFaction();
  return (
    <UiFactionButton
      {...(rest as ActionProps)}
      skin={prefix + "-btn-up"}
      className={mergeClasses(selected && s.selected, rest.disabled && s.faded, className)}
      // Facility.cs:50-51 —— ContentPresenter Margin 8,3（叠在壳的 Padding 4,10 上，外框尺寸不变）
      contentStyle={{ margin: "3px 8px", position: "relative" }}
      /*
       * Facility.cs:251 / :383 —— 页签与筛选钮点击先播 Navigation，再执行自己的动作（先播，免得跳屏卸载后没声）。
       * 冒泡层的监听不拦 onClick：界面照走，只是先响一声。
       */
      onClickCapture={() => deck.click("Navigation")}
    >
      {children}
    </UiFactionButton>
  );
}

/** Facility.cs:117-136 SectionHeader —— 17.5 Bold 标题 + 右侧 11.5 小标签（subtitle 为空则不出标签）。 */
export function SectionHeader({ title, accent, subtitle }: { title: string; accent: string; subtitle?: string }) {
  const s = useStyles();
  return (
    <div className={s.section}>
      <span className={s.sectionTitle} style={{ color: accent }}>
        {title}
      </span>
      {subtitle ? (
        <span className={s.sectionTag} style={{ borderColor: accent }}>
          {subtitle}
        </span>
      ) : null}
    </div>
  );
}

/** Facility.cs:138-149 FacilityFrame —— 卡框 + 左侧 3px 品质条；悬停换成 -card-hover 皮肤。 */
export function FacilityFrame({ prefix, stripe, children }: { prefix: string; stripe?: string; children: ReactNode }) {
  const s = useStyles();
  const [hover, setHover] = useState(false);
  return (
    <div
      className={s.frame}
      onMouseEnter={() => {
        setHover(true);
        deck.click("Hover"); // Facility.cs:146
      }}
      onMouseLeave={() => setHover(false)}
    >
      <SkinBox state={prefix + "-card" + (hover ? "-hover" : "")} stretch style={{ position: "absolute", inset: 0 }} />
      {stripe ? <span aria-hidden className={s.frameStripe} style={{ background: stripe }} /> : null}
      <div className={s.frameBody} style={{ padding: stripe ? "10px 12px 10px 14px" : "10px 12px" }}>
        {children}
      </div>
    </div>
  );
}

/** Facility.cs:151-162 TwoPaneWorkspace —— 两栏 + 中间 12px 空列。 */
export function TwoPane({ leftStars, rightStars, left, right }: { leftStars: number; rightStars: number; left: ReactNode; right: ReactNode }) {
  const s = useStyles();
  return (
    <div className={s.twoPane} style={{ gridTemplateColumns: leftStars + "fr 12px " + rightStars + "fr" }}>
      <div className={s.pane}>{left}</div>
      <div />
      <div className={s.pane}>{right}</div>
    </div>
  );
}

/** Facility.cs:379-392 / 247-260 —— 指挥官页顶上的两枚阵营页签。 */
export function TabRow({ children }: { children: ReactNode }) {
  const s = useStyles();
  return <div className={s.tabRow}>{children}</div>;
}

/**
 * Market.cs:79-90 ItemArt 的候选表 —— 帧里 icon 本就是 assets/ 下的路径（inventory.py:6-10）。
 * 这里只把「缺前缀」与「带了外层路径」两种写法归到 assets/icons/；仍找不到就交空 path 出占位
 * （PORT-CONTRACT §7.1），盒子照 size 画，缺图不会缩成方块里的另一个方块。
 */
function itemArt(icon: string | null): string {
  if (!icon) return "";
  const local = /^(https?:)?\/\//i.test(icon) ? "icons/" + (icon.split("/").pop() ?? "") : icon.replace(/^\/+/, "");
  if (local.startsWith("assets/")) return local;
  if (local.startsWith("icons/") || local.startsWith("commanders/")) return "assets/" + local;
  return "assets/icons/" + (local.split("/").pop() ?? local);
}

/** Market.cs:115-125 ItemIcon —— 品质色描边 + 图集占位（PORT-CONTRACT §7.1）。 */
export function ItemIcon({ icon, quality, size }: { icon: string | null; quality: number; size: number }) {
  const s = useStyles();
  return (
    <span className={s.itemIcon} style={{ width: size, height: size, borderColor: rankColor(quality) }}>
      <AssetImage path={itemArt(icon)} fit="contain" className={s.itemArt} />
    </span>
  );
}

/**
 * Market.cs:134-146 ShopBust 的裁剪矩形 (left, top, right, bottom)。
 * 放进 BridgeWindow.xaml:237-238 的 76×76 框时照 Image 的 Stretch=UniformToFill + VerticalAlignment=Top：
 * 以宽为准放大到 76，纵向溢出从顶端裁掉 —— 不做非等比拉伸（立绘被压扁就是从这儿来的）。
 */
export const BUST: Record<string, [left: number, top: number, right: number, bottom: number]> = {
  raynor: [0.1, 0.0, 0.91, 0.53],
  kerrigan: [0.32, 0.15, 0.85, 0.62],
  artanis: [0.16, 0.0, 0.8, 0.58],
  mengsk: [0.31, 0.12, 0.7, 0.58],
  stukov: [0.21, 0.05, 0.72, 0.56],
};
/**
 * 头像框里的立绘（BridgeWindow.xaml:237-238）：76×76 · 1.5px #688BA4 · 圆角 4 · #0A1622 · ClipToBounds · 右 Margin 14。
 * 内层按 ShopBust 矩形定宽、左对齐顶对齐，多出来的部分由这一层的 overflow:hidden 裁掉（Stretch=UniformToFill）。
 */
export function CommanderBust({ id }: { id: string }) {
  const [left, top, right] = BUST[id] ?? [0, 0, 0.64];
  const width = 76 / Math.max(0.01, right - left);
  return (
    <span
      style={{
        position: "relative",
        width: "76px",
        height: "76px",
        flexShrink: 0,
        marginRight: "14px",
        overflow: "hidden",
        boxSizing: "border-box",
        border: "1.5px solid #688BA4",
        borderRadius: "4px",
        background: "#0A1622",
      }}
    >
      <AssetImage
        path={"assets/commanders/" + id + ".png"}
        alt={id}
        fit="cover"
        width={width}
        height={76}
        style={{ objectPosition: left * 100 + "% " + top * 100 + "%" }}
      />
    </span>
  );
}

/** Facility.cs:422-426 / 498 —— 细进度条（WPF ProgressBar，BorderThickness 0）。provisional：等 src/ui 收编。 */
export function ProgressBar({ value, max, height, color, background, margin }: { value: number; max: number; height: number; color: string; background: string; margin?: string }) {
  const s = useStyles();
  const ratio = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0;
  return (
    <div
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      className={s.progress}
      style={{ height, background, margin }}
    >
      <span className={s.progressFill} style={{ width: ratio * 100 + "%", background: color }} />
    </div>
  );
}

/** Market.cs:127-133 ItemTip —— ToolTip 固定底色 8,24,35 + 品质色边框 */
function TipBody({ name, detail, quality }: { name: string; detail: string; quality: number }) {
  const color = rankColor(quality);
  return (
    <span style={{ display: "block", maxWidth: "360px", padding: "6px 8px", lineHeight: "20px", background: "rgb(8, 24, 35)", border: "1px solid " + color, borderRadius: "3px" }}>
      <span style={{ fontSize: "14.5px", fontWeight: 600, color: "#FFFFFF" }}>{name}</span>
      <span style={{ fontSize: "12.5px", fontWeight: 600, color }}>{"　·　" + rankName(quality)}</span>
      <span style={{ display: "block", fontSize: "13px", whiteSpace: "pre-wrap", marginTop: "6px" }}>{detail}</span>
    </span>
  );
}

/** Facility.cs:444-478 一张货架卡片：图标 + 名称 + 品质 + （非紧凑时）说明 + 底部购买钮。 */
function OfferCard({
  row,
  prefix,
  compact,
  running,
  send,
}: {
  row: QuoteRow;
  prefix: string;
  compact: boolean;
  running: boolean;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  // facility.py:82-87 + inventory.py:6-10 —— quality 在同一个 dict 里，不会缺
  const quality = row.quality;
  const color = rankColor(quality);
  return (
    <GameTooltip relationship="description" content={<TipBody name={row.name} detail={row.description} quality={quality} />}>
      <div>
        <FacilityFrame prefix={prefix} stripe={color}>
          <div className={s.offer}>
            <div className={s.offerInfo}>
              <div className={s.offerHead}>
                <ItemIcon icon={row.icon} quality={quality} size={compact ? 38 : 44} />
                <div className={s.offerTitles}>
                  <span className={s.offerName}>{row.name}</span>
                  <span className={s.offerRank} style={{ color }}>
                    {rankName(quality)}
                  </span>
                </div>
              </div>
              {compact ? null : <CardText text={row.description} size={13} color="#B0C4DE" />}
            </div>
            <FactionButton
              prefix={prefix}
              disabled={running || !row.eligible}
              onClick={() => {
                deck.click("Upgrade"); // Facility.cs:455
                send({ action: "facility_buy", token: row.token });
              }}
              style={{ marginTop: "8px" }}
            >
              <span className={s.priceRow}>
                <span className={s.priceStatus}>{row.status + "　"}</span>
                <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={14} height={14} style={{ marginRight: "4px" }} />
                <span className={s.priceValue}>{row.price}</span>
              </span>
            </FactionButton>
          </div>
        </FacilityFrame>
      </div>
    </GameTooltip>
  );
}

/** Facility.cs:438-480 BuildOfferCards */
export function OfferCards({
  rows,
  prefix,
  compact,
  running,
  columns,
  send,
}: {
  rows: QuoteRow[];
  prefix: string;
  compact: boolean;
  running: boolean;
  columns: number;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  if (rows.length === 0) return <CardText text="此轮没有可提供的项目。" size={14} color="#B0C4DE" />;
  return (
    <div className={s.cards} style={{ gridTemplateColumns: "repeat(" + columns + ", minmax(0, 1fr))" }}>
      {rows.map((row) => (
        <OfferCard key={row.token} row={row} prefix={prefix} compact={compact} running={running} send={send} />
      ))}
    </div>
  );
}

/** Facility.cs:430-436 BuildOfferPane */
export function OfferPane({
  title,
  rows,
  accent,
  prefix,
  compact,
  running,
  columns,
  subtitle,
  send,
}: {
  title: string;
  rows: QuoteRow[];
  accent: string;
  prefix: string;
  compact: boolean;
  running: boolean;
  columns: number;
  subtitle: string;
  send: (action: Action) => void;
}) {
  return (
    <div>
      <SectionHeader title={title} accent={accent} subtitle={subtitle} />
      <OfferCards rows={rows} prefix={prefix} compact={compact} running={running} columns={columns} send={send} />
    </div>
  );
}

/** Facility.cs:482-535 BuildTraitsPane —— 凯瑞甘与斯托科夫共用。 */
export function TraitsPane({
  frame,
  accent,
  prefix,
  running,
  send,
}: {
  /** 只有凯瑞甘与斯托科夫两个成员带这几个字段（facility.py:129-133），判别联合保证在页里读得到 */
  frame: Pick<KerriganFacilityFrame | StukovFacilityFrame, "commander" | "level" | "levelCap" | "remaining" | "traits">;
  accent: string;
  prefix: string;
  running: boolean;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  const level = frame.level;
  const cap = frame.levelCap;
  const remaining = frame.remaining;
  const traits = frame.traits;
  const hero = frame.commander === "stukov" ? "斯托科夫" : "凯瑞甘";
  return (
    <div>
      <SectionHeader title={hero + " · 等级 " + level + " / " + cap} accent={accent} subtitle={"可用属性点 " + remaining} />
      <FacilityFrame prefix={prefix} stripe={accent}>
        <div className={s.traitsHead}>
          <div className={s.traitsLevel}>
            <span className={s.traitsRemain} style={{ color: remaining > 0 ? "#FFD700" : "#FFFFFF" }}>
              {"可分配点数：" + remaining}
            </span>
            <ProgressBar value={level} max={100} height={5} color={accent} background="#161A24" margin="5px 0 0" />
          </div>
          <FactionButton
            prefix={prefix}
            disabled={running}
            onClick={() => {
              deck.click("Navigation"); // Facility.cs:492
              send({ action: "allocate", key: "reset", step: 0 });
            }}
          >
            重置加点
          </FactionButton>
        </div>
      </FacilityFrame>
      <div className={s.grid2}>
        {traits.map((trait) => (
          <FacilityFrame key={trait.key} prefix={prefix} stripe={trait.points > 0 ? accent : undefined}>
            <div className={s.traitTitleRow}>
              <span className={s.traitName}>{trait.name}</span>
              <span className={s.traitPoints} style={{ color: trait.points > 0 ? "#FFD700" : "#778899" }}>
                {trait.points + " 点"}
              </span>
            </div>
            <span className={s.traitDelta} style={{ color: accent }}>
              {signed(trait.delta, "0") + "（每点 " + signed(trait.step, "+0") + "）"}
            </span>
            <div className={s.traitButtons}>
              <FactionButton
                prefix={prefix}
                disabled={running || !(trait.points > 0)}
                onClick={() => {
                  deck.click("Upgrade"); // Facility.cs:524
                  send({ action: "allocate", key: trait.key, step: -1 });
                }}
              >
                －
              </FactionButton>
              <FactionButton
                prefix={prefix}
                disabled={running || !trait.add}
                onClick={() => {
                  deck.click("Upgrade"); // Facility.cs:524
                  send({ action: "allocate", key: trait.key, step: 1 });
                }}
              >
                ＋
              </FactionButton>
            </div>
          </FacilityFrame>
        ))}
      </div>
    </div>
  );
}

/** BridgeWindow.xaml:232-258 —— 94px 头部条：76 头像 + 可用军费胶囊 + 归属/标题。 */
export function FacilityHeader({ frame }: { frame: FacilityShellFrame }) {
  const s = useHeader();
  const look = commanderLook(frame.commander);
  const credits = frame.credits;
  const floor = frame.creditFloor;
  const walletStyle = { color: credits < 0 ? "#FF8E82" : "#F6D78F" };
  return (
    <div className={s.headerRow}>
      <div className={s.banner}>
        <SkinBox state={look.prefix + "-panel"} stretch style={{ position: "absolute", inset: 0 }} />
        <div className={s.bannerRow}>
          <CommanderBust id={frame.commander} />
          <div className={s.titles}>
            <span className={s.owner} style={{ color: look.accent }}>
              {look.owner}
            </span>
            <span className={s.name} style={{ color: look.accent }}>
              {look.title}
            </span>
          </div>
          <div className={s.wallet}>
            <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={20} height={20} style={{ marginRight: "8px" }} />
            <div>
              <span className={s.walletLabel}>可用军费</span>
              <span className={s.walletValue} style={walletStyle}>
                {floor < 0 ? credits + " 军费（底线 " + floor + "）" : credits + " 军费"}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/** 头部条自身的三段式样式单独一个 makeStyles，免得和卡片度量混在一起。 */
const useHeader = makeStyles({
  /** BridgeWindow.xaml:233 —— RowDefinition Height 94 */
  headerRow: { height: "94px", flexShrink: 0 },
  /** BridgeWindow.xaml:234 —— Grid Margin 12,8,12,4 · ClipToBounds */
  banner: { position: "relative", height: "82px", margin: "8px 12px 4px", overflow: "hidden" },
  /**
   * BridgeWindow.xaml:234-235 —— DockPanel Margin 12,8,16,8 是排在 Grid 里、由 Grid 让位的；
   * 这里直接把 12/16 放到左右内边距上、8 放到上下 —— 再叠一层 margin 会把 76 高的立绘挤出 82 的横幅，
   * 被 ClipToBounds 裁掉上下各 6px。上下各 8 后内容区正好 66，立绘按 WPF 的方式溢出、由横幅裁。
   */
  bannerRow: { position: "relative", display: "flex", alignItems: "center", height: "100%", padding: "8px 16px 8px 12px", boxSizing: "border-box" },
  /** BridgeWindow.xaml:239-248 —— 右停靠的军费胶囊：Padding 14,7 · Background #B00A1925 · BorderBrush #768D9E */
  wallet: { display: "flex", alignItems: "center", marginLeft: "auto", padding: "7px 14px", border: "1px solid #768D9E", borderRadius: "4px", background: "#B00A1925" },
  walletLabel: { display: "block", fontSize: "11.5px", color: "#A7C4D6" },
  walletValue: { display: "block", fontSize: "17px", fontWeight: 700 },
  /** BridgeWindow.xaml:249-252 */
  titles: { display: "flex", flexDirection: "column", justifyContent: "center", minWidth: 0, flex: 1 },
  owner: { fontSize: "14px", fontWeight: 600, lineHeight: "20px" },
  name: { fontSize: "25px", fontWeight: 700, lineHeight: "34px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
});
