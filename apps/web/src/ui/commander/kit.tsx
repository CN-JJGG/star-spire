import { highlightDescription } from "../textHighlights";
/**
 * 指挥官页的公共控件：外壳、横幅、栏目标题、卡片、栅格、页签、按钮、数值件。
 *
 * 一个视觉控件 = 一个导出组件（AGENTS.md 硬规则）；屏里只组合，不手写样式。
 * 颜色与尺寸全部来自 styles/commander.css 的 --ck-* 令牌与 ck-* 类，组件里不写颜色字面量。
 * 主题色由 CommanderScope / CommanderScreen 按指挥官注入（--ck-accent / --ck-accent-rgb）。
 * 造型语言由同一处注入的 data-race 决定（见 styles/commander.css 的 [data-race] 三块）。
 */
import { Tooltip } from "@fluentui/react-components";
import { cloneElement, useEffect, useRef, useState, type CSSProperties, type ReactElement, type ReactNode, type Ref } from "react";
import { createPortal } from "react-dom";
import { deck, type ClickCue } from "../../audio";
import { CommanderModel, commanderModelStill } from "../../stage3d/CommanderModel";
import { AssetImage } from "../AssetImage";
import { pub } from "../paths";
import { ArtBackdrop } from "./decor";
import { BUST, commanderLook, hexToRgb, itemArt, primaryInk, rankColor, rankName } from "./theme";

/** CSS 自定义属性塞进 style 时 TS 不认，统一次断言。 */
const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/**
 * 指挥官种族 → 设计语言（commander.css 的 [data-race] 块据此换造型）。
 * 认不出的 id 一律按泰伦（最中性的那一套），所以这张表可以只列认识的。
 */
const RACE: Record<string, "terran" | "protoss" | "zerg"> = {
  raynor: "terran",
  mengsk: "terran",
  artanis: "protoss",
  abathur: "zerg",
  kerrigan: "zerg",
  // 斯托科夫走「感染泰伦」：泰伦硬边骨架 + 紫肉色腐化场（styles/stukov-controls.css）。
  stukov: "terran",
  dehaka: "zerg",
};

const raceOf = (id: string) => RACE[id] ?? "terran";

function scopeStyle(id: string, style?: CSSProperties): CSSProperties {
  const look = commanderLook(id);
  return vars({
    "--ck-accent": look.accent,
    "--ck-accent-rgb": hexToRgb(look.accent),
    // 压在主题色实心上的字色（购买钮等）：浅主题色 → 深墨，暗主题色 → 浅字，两档都不是黑色
    "--ck-accent-ink": primaryInk(id, look.accent),
    ...(style ?? {}),
  });
}

/* ───── 作用域与外壳 ───── */

/** 主题色作用域：给任意子树注入 --ck-accent / --ck-accent-rgb。 */
export function CommanderScope({
  id,
  className,
  style,
  children,
}: {
  id: string;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  return (
    <div className={"ck-scope" + (className ? " " + className : "")} data-race={raceOf(id)} data-commander={id} style={scopeStyle(id, style)}>
      {children}
    </div>
  );
}

/** 标题用模型定帧，军需官柜台用动态模型。 */
export function CommanderPortrait({ id, size = 72, live = false }: { id: string; size?: number; live?: boolean }) {
  const [left, top, right, bottom] = BUST[id] ?? [0.1, 0.05, 0.9, 0.55];
  const still = commanderModelStill(id, live ? "bust" : "avatar");
  const fallback = still ? (
    <img src={pub(still)} className="ck-model-still" alt="" decoding="async" />
  ) : (
    <AssetImage
      path={"assets/commanders/" + id + ".png"}
      alt=""
      fit="cover"
      style={{ width: "100%", height: "100%", objectPosition: ((left + right) / 2) * 100 + "% " + ((top + bottom) / 2) * 100 + "%" }}
    />
  );
  return (
    <div className="ck-portrait" style={{ width: size, height: size }}>
      {live ? <CommanderModel key={id} id={id} fallback={fallback} bust /> : fallback}
    </div>
  );
}

/** 军费胶囊（横幅右侧）。 */
export function Wallet({ label, value, negative }: { label: string; value: ReactNode; negative?: boolean }) {
  return (
    <div className="ck-wallet">
      <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={20} height={20} />
      <div>
        <div className="ck-wallet-label">{label}</div>
        <div className="ck-wallet-value" data-negative={negative ? "true" : undefined}>
          {value}
        </div>
      </div>
    </div>
  );
}

/** 头部横幅：立绘 + 归属行 + 标题 + 右侧槽位。 */
export function CommanderBanner({
  id,
  title,
  owner,
  sub,
  right,
}: {
  id: string;
  title?: string;
  owner?: string;
  sub?: ReactNode;
  right?: ReactNode;
}) {
  const look = commanderLook(id);
  return (
    <header className="ck-banner">
      <CommanderPortrait id={id} />
      <div className="ck-banner-text">
        <span className="ck-banner-owner">{owner ?? look.owner}</span>
        <span className="ck-banner-title">{title ?? look.title}</span>
        {sub ? <span className="ck-banner-sub">{sub}</span> : null}
      </div>
      {right ? <div className="ck-banner-right">{right}</div> : null}
    </header>
  );
}

/**
 * 整屏外壳：背景层 + 横幅 + 滚动主体。
 * @param banner 传 null 不画横幅（原始进化腔自己排页签行）；传节点则用它替换默认横幅。
 * @param full   不让出 54 顶栏与 51 底栏（由调用方自己让位时用）。
 */
export function CommanderScreen({
  id,
  title,
  owner,
  sub,
  right,
  banner,
  full,
  backdrop,
  backdropOpacity,
  backdropPosition,
  decor,
  raw,
  bodyRef,
  dataScreen,
  children,
}: {
  id: string;
  title?: string;
  owner?: string;
  sub?: ReactNode;
  right?: ReactNode;
  banner?: ReactNode | null;
  full?: boolean;
  /** 背景美术（public/ 下的相对路径），例如 "assets/commanders/background_swarm.png" */
  backdrop?: string;
  backdropOpacity?: number;
  backdropPosition?: string;
  /** 额外的装饰层（绝对定位在主体之下），比如一侧的全身立绘 */
  decor?: ReactNode;
  /** 不套默认的滚动主体与纵向堆叠：屏自己排版时用（仍在主题色作用域里） */
  raw?: boolean;
  bodyRef?: Ref<HTMLDivElement>;
  dataScreen?: string;
  children: ReactNode;
}) {
  return (
    <div
      className="ck-scope ck-screen"
      onScrollCapture={markCardScroll}
      data-race={raceOf(id)}
      data-commander={id}
      data-screen={dataScreen}
      style={scopeStyle(id, full ? { top: 0, bottom: 0 } : undefined)}
    >
      {backdrop ? <ArtBackdrop path={backdrop} opacity={backdropOpacity} position={backdropPosition} /> : null}
      {decor}
      {banner === null ? null : (banner ?? <CommanderBanner id={id} title={title} owner={owner} sub={sub} right={right} />)}
      {raw ? (
        children
      ) : (
        <div className="ck-body" ref={bodyRef}>
          <div className="ck-stack">{children}</div>
        </div>
      )}
    </div>
  );
}

/* ───── 结构件 ───── */

/** 纵向堆叠（间距走 --ck-gap）。 */
export function Stack({ children, className, style }: { children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <div className={"ck-stack" + (className ? " " + className : "")} style={style}>
      {children}
    </div>
  );
}

/** 分块进场：index 决定延迟（--ck-i），动画总闸在 commander.css。 */
export function Reveal({ index = 0, children, className, style }: { index?: number; children: ReactNode; className?: string; style?: CSSProperties }) {
  return (
    <div className={"ck-reveal" + (className ? " " + className : "")} style={vars({ "--ck-i": index, ...(style ?? {}) })}>
      {children}
    </div>
  );
}

/** 栏目标题：标题 + 渐隐细线 + 右侧说明胶囊 / 动作。 */
export function SectionHeader({ title, sub, right }: { title: ReactNode; sub?: ReactNode; right?: ReactNode }) {
  return (
    <div className="ck-section">
      <span className="ck-section-title">{title}</span>
      <span className="ck-section-rule" />
      {sub ? <span className="ck-section-sub">{sub}</span> : null}
      {right ? <span className="ck-section-right">{right}</span> : null}
    </div>
  );
}

/** 自适应栅格：min 是列的最小宽度（px），窗口窄了自动少排几列。 */
export function Grid({ min = 240, children, className, style }: { min?: number; children: ReactNode; className?: string; style?: CSSProperties }) {
  // --ck-min 必须带单位：CSS 的 min() 不认无单位数字，缺了整条 grid-template-columns 会被判无效。
  return (
    <div className={"ck-grid" + (className ? " " + className : "")} style={vars({ "--ck-min": min + "px", ...(style ?? {}) })}>
      {children}
    </div>
  );
}

/** 两栏工作区：left / right 是栏宽比（与基线 TwoPaneWorkspace 的星数同一含义）。 */
export function TwoPane({
  left,
  right,
  leftStars = 4.4,
  rightStars = 5.6,
}: {
  left: ReactNode;
  right: ReactNode;
  leftStars?: number;
  rightStars?: number;
}) {
  return (
    <div className="ck-twopane" style={vars({ "--ck-left": leftStars + "fr", "--ck-right": rightStars + "fr" })}>
      <div className="ck-stack">{left}</div>
      <div className="ck-stack">{right}</div>
    </div>
  );
}

/* ───── 卡片 ───── */

export interface CardProps {
  children: ReactNode;
  /** 左侧色条（品质色 / 主题色）；不给就不画 */
  stripe?: string;
  tone?: "default" | "raised" | "ghost";
  /** 悬停抬起 + 描边提亮（纯视觉，不带点击） */
  interactive?: boolean;
  selected?: boolean;
  disabled?: boolean;
  /** 悬停时播的音效（Facility.cs:146 的 Hover） */
  hoverSound?: ClickCue | null;
  className?: string;
  style?: CSSProperties;
  /**
   * 透传给底板的 data-* 属性。战前简报的行靠 `data-kind` / `data-tone` 上色
   * （screens/story/briefing.css），以前这两个属性被 Card 静默吃掉，
   * 于是「祝福绿 / 诅咒红」一直没生效。
   */
  [data: `data-${string}`]: string | undefined;
}

/** 卡片：底板 + 细边 + 可选左侧色条。 */
// Scroll capture is passive in practice (scroll cannot be cancelled). No layout reads.
let lastCardScroll = -Infinity;
function markCardScroll() {
  lastCardScroll = performance.now();
}
function cardsScrolling() {
  return performance.now() - lastCardScroll < 100;
}

export function Card({ children, stripe, tone, interactive, selected, disabled, hoverSound = "Hover", className, style, ...rest }: CardProps) {
  return (
    <div
      className={"ck-card" + (className ? " " + className : "")}
      data-stripe={stripe ? "" : undefined}
      data-tone={tone}
      data-interactive={interactive ? "true" : undefined}
      data-selected={selected ? "true" : undefined}
      data-disabled={disabled ? "true" : undefined}
      style={vars({ "--ck-stripe": stripe, ...(style ?? {}) })}
      onMouseEnter={hoverSound ? () => { if (!cardsScrolling()) deck.click(hoverSound); } : undefined}
      {...rest}
    >
      {children}
    </div>
  );
}

/** 空态：没有内容时的话术。 */
export function EmptyState({ title, text }: { title?: ReactNode; text?: ReactNode }) {
  return (
    <div className="ck-empty">
      {title ? <span className="ck-empty-title">{title}</span> : null}
      {text ? <span>{text}</span> : null}
    </div>
  );
}

/* ───── 页签 ───── */

export interface TabItem {
  key: string;
  label: ReactNode;
  disabled?: boolean;
}

/** 分段页签（Facility.cs:379-392 / 247-260 的那两枚阵营页签）。 */
export function Tabs({
  items,
  value,
  onChange,
  sound = "Navigation",
  ariaLabel,
  className,
}: {
  items: TabItem[];
  value: string;
  onChange: (key: string) => void;
  sound?: ClickCue | null;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <div className={className ? `ck-tabs ${className}` : "ck-tabs"} role="tablist" aria-label={ariaLabel}>
      {items.map((item) => (
        <button
          key={item.key}
          type="button"
          role="tab"
          className="ck-tab"
          aria-selected={item.key === value}
          disabled={item.disabled}
          onClick={() => {
            if (sound) deck.click(sound);
            onChange(item.key);
          }}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

/* ───── 按钮 ───── */

export interface ButtonProps {
  children: ReactNode;
  onClick?: () => void;
  variant?: "default" | "primary" | "gold" | "danger" | "ghost";
  size?: "sm" | "md" | "lg";
  block?: boolean;
  disabled?: boolean;
  /** 点击前播的音效；null 不播 */
  sound?: ClickCue | null;
  title?: string;
  /** 只有图标 / 符号的按钮要念出它做什么 */
  ariaLabel?: string;
  className?: string;
  style?: CSSProperties;
}

/** 按钮：点击先播音效再执行动作（基线各屏的写法：先响，免得跳屏后没声）。 */
export function Button({
  children,
  onClick,
  variant = "default",
  size = "md",
  block,
  disabled,
  sound = "Navigation",
  title,
  ariaLabel,
  className,
  style,
}: ButtonProps) {
  return (
    <button
      type="button"
      className={"ck-btn" + (className ? " " + className : "")}
      data-variant={variant === "default" ? undefined : variant}
      data-size={size === "md" ? undefined : size}
      data-block={block ? "true" : undefined}
      disabled={disabled}
      title={title}
      aria-label={ariaLabel}
      style={style}
      onClick={() => {
        if (sound) deck.click(sound);
        onClick?.();
      }}
    >
      {children}
    </button>
  );
}

export interface StepperProps {
  onDecrease: () => void;
  onIncrease: () => void;
  decreaseDisabled?: boolean;
  increaseDisabled?: boolean;
  /** 两颗钮只有符号，没有文字：念出它们各自做什么 */
  decreaseLabel: string;
  increaseLabel: string;
  sound?: ClickCue | null;
}

/**
 * 加减一对（加点 / 数量）：一颗方框、两半等宽、中间一道分隔线，符号用 CSS 画。
 * 全角「－」「＋」在不同字体里宽度不等，分成两颗钮会一宽一窄；这里两半同宽，整组左右对称。
 */
export function Stepper({
  onDecrease,
  onIncrease,
  decreaseDisabled,
  increaseDisabled,
  decreaseLabel,
  increaseLabel,
  sound = "Upgrade",
}: StepperProps) {
  return (
    <span className="ck-step">
      <Button size="sm" className="ck-step-btn" sound={sound} disabled={decreaseDisabled} ariaLabel={decreaseLabel} onClick={onDecrease}>
        <i className="ck-step-glyph" data-dir="minus" aria-hidden />
      </Button>
      <Button size="sm" className="ck-step-btn" sound={sound} disabled={increaseDisabled} ariaLabel={increaseLabel} onClick={onIncrease}>
        <i className="ck-step-glyph" data-dir="plus" aria-hidden />
      </Button>
    </span>
  );
}

/* ───── 数值件 ───── */

/** 细进度条（Facility.cs:422-426 / :498）。 */
export function Meter({ value, max, tone, label }: { value: number; max: number; tone?: "gold"; label?: string }) {
  const ratio = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0;
  return (
    <div className="ck-meter" data-tone={tone} role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={max}>
      <div className="ck-meter-fill" style={{ width: ratio * 100 + "%" }} />
    </div>
  );
}

/** 指标块：标签 + 数值 + 补充说明。 */
export function Stat({ label, value, hint, tone }: { label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: "gold" | "ok" | "danger" | "accent" }) {
  return (
    <div className="ck-stat" data-tone={tone}>
      <span className="ck-stat-label">{label}</span>
      <span className="ck-stat-value">{value}</span>
      {hint ? <span className="ck-stat-hint">{hint}</span> : null}
    </div>
  );
}

/* ───── 图标与提示 ───── */

/** 品质描边的图标框（Market.cs:115-125 ItemIcon）。 */
export function ItemIcon({ icon, quality, size = 44 }: { icon: string | null; quality: number; size?: number }) {
  return (
    <span className="ck-icon" style={vars({ width: size, height: size, "--ck-rank": rankColor(quality) })}>
      <AssetImage path={itemArt(icon)} fit="contain" />
    </span>
  );
}

/**
 * 悬停 / 聚焦提示：自己量触发元素的视口矩形，用 portal 画在 body 上（固定定位）。
 *
 * 不用 Fluent 的 Tooltip：商品卡外面套着 monohud 的 MonohudProvider（它不转发 ref），
 * Fluent 量不到触发元素，提示会被画到容器顶上并盖住一整排卡片（商店遗物区悬停时就是这样）。
 * children 必须是能接 ref 与事件的原生元素（div / span / button）。
 */
export function HoverTip({
  name,
  detail,
  quality,
  onlyWhen,
  children,
}: {
  name: ReactNode;
  /** 说明；卡面上已经写着就别再传，悬停只补卡面看不到的那部分 */
  detail?: ReactNode;
  quality: number;
  /** 悬停时先问一句要不要出提示：卡面信息齐全就不出 */
  onlyWhen?: (el: HTMLElement) => boolean;
  children: ReactElement;
}) {
  const ref = useRef<HTMLElement | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number; place: "above" | "below" } | null>(null);
  const show = () => {
    const el = ref.current;
    if (!el || (onlyWhen && !onlyWhen(el))) return;
    const r = el.getBoundingClientRect();
    const above = r.top > 200;
    setPos({ left: r.left + r.width / 2, top: above ? r.top - 10 : r.bottom + 10, place: above ? "above" : "below" });
  };
  // Only the hovered card watches scrolling. Wait for the wheel to settle
  // before measuring a clipped title or positioning a portal over a moving card.
  const timer = useRef<number | undefined>(undefined);
  const hide = () => {
    window.clearTimeout(timer.current);
    setPos(null);
  };
  const enter = () => {
    window.clearTimeout(timer.current);
    if (cardsScrolling()) timer.current = window.setTimeout(enter, 110);
    else show();
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);
  useEffect(() => {
    if (!pos) return;
    const el = ref.current;
    const move = (event: Event) => {
      if (!(event.target instanceof Element) || !el || !event.target.contains(el)) return;
      markCardScroll();
      hide();
      if (el.matches(":hover")) enter();
    };
    document.addEventListener("scroll", move, true);
    return () => document.removeEventListener("scroll", move, true);
  }, [pos]);
  const child = children as ReactElement<{
    ref?: Ref<HTMLElement>;
    onMouseEnter?: () => void;
    onMouseLeave?: () => void;
    onFocus?: () => void;
    onBlur?: () => void;
  }>;
  return (
    <>
      {cloneElement(child, { ref, onMouseEnter: enter, onMouseLeave: hide, onFocus: show, onBlur: hide })}
      {pos
        ? createPortal(
            <div
              className="ck-tip-float"
              role="tooltip"
              data-place={pos.place}
              style={vars({ left: pos.left, top: pos.top, "--ck-rank": rankColor(quality) })}
            >
              <span className="ck-card-title">{name}</span>
              <span className="ck-rank">{"　·　" + rankName(quality)}</span>
              {detail ? <span className="ck-card-text">{typeof detail === "string" ? highlightDescription(detail) : detail}</span> : null}
            </div>,
            document.body,
          )
        : null}
    </>
  );
}

/**
 * 战斗进行中的叠加层：关卡启动中或进行中（route.running）时盖在内容区上，
 * 顶栏与底栏照常可点（菜单 / 导航不拦）。只在 running 时渲染。
 */
export function BattleOverlay({ running, title, text, children }: { running: boolean; title?: ReactNode; text?: ReactNode; children?: ReactNode }) {
  if (!running) return null;
  return (
    <div className="ck-battle" role="status" aria-live="polite">
      <div className="ck-battle-panel">
        <span className="ck-battle-title">{title ?? "战斗进行中"}</span>
        <span className="ck-battle-text">{text ?? "关卡已启动或正在战斗中，结束后回到这里继续。"}</span>
        {children}
      </div>
    </div>
  );
}

/** 提示气泡：名称 + 品质 + 说明（Market.cs:127-133 ItemTip）。 */
export function Tip({ name, detail, quality, children }: { name: ReactNode; detail: ReactNode; quality: number; children: ReactElement }) {
  return (
    <Tooltip
      relationship="description"
      content={
        <span className="ck-tip" style={vars({ "--ck-rank": rankColor(quality) })}>
          <span className="ck-card-title">{name}</span>
          <span className="ck-rank">{"　·　" + rankName(quality)}</span>
          <span className="ck-card-text">{typeof detail === "string" ? highlightDescription(detail) : detail}</span>
        </span>
      }
    >
      {children}
    </Tooltip>
  );
}
