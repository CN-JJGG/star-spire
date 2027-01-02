import { highlightDescription } from "./textHighlights";
import { forwardRef, type ComponentProps, type ReactElement, type ReactNode } from "react";
import { AssetImage } from "./AssetImage";
import { FeedbackLink } from "./FeedbackLink";
import { Button as MonoButton, DataList, Input, MonohudProvider, Panel, Select, Slider, Switch, Tooltip } from "./monohud";
import "./hud.css";

/**
 * HUD 控件 —— 全站共用的一套 sci-fi 控件（主菜单、设置、浮窗都用它）。
 *
 * 骨架是 monohud（斜切、锁定角标、下拉 / 开关 / 滑杆），皮肤在 hud.css；
 * 颜色只有主题色 --ss-home-accent（= 阵营强调色），其余都由它派生。
 *
 * 用法：整屏（或整组浮窗）包一次 <HudProvider>，里面再用下面的控件。
 * 带弹层的控件（下拉）会把弹层挂到 Provider 上，所以必须包。
 */

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

/** Provider：monohud 的 Provider + 我们的令牌与字体（见 hud.css 的 .ss-hud）。 */
export function HudProvider({ className, children, ...props }: ComponentProps<typeof MonohudProvider>) {
  return (
    <MonohudProvider theme="ion" detail="minimal" distortion={0} className={cx("ss-hud", className)} {...props}>
      {children}
    </MonohudProvider>
  );
}

export type HudTone = "hero" | "action" | "row" | "danger";

export interface HudButtonProps extends Omit<ComponentProps<"button">, "children"> {
  /** hero 主题色实心主按钮 · action 毛玻璃次按钮 · row 列表行 / 页签 · danger 危险操作 */
  tone?: HudTone;
  /** 撑满一行（菜单、页签）；false = 按内容宽（底栏、浮窗按钮） */
  block?: boolean;
  /** 行首序号，如 "01" */
  index?: ReactNode;
  /** 行尾小字（另一种语言） */
  sub?: ReactNode;
  arrow?: boolean;
  /** row 的选中态 */
  selected?: boolean;
  children?: ReactNode;
}

/**
 * 按钮。给了 index / sub / arrow 之一就按「序号 + 标签 + 小字 + 箭头」的行结构排，否则就是一颗普通按钮。
 * hero 永远走行容器：扫光挂在行容器的 ::before 上（按钮自己的 ::before / ::after 是 monohud 的边层与底板）。
 */
export const HudButton = forwardRef<HTMLButtonElement, HudButtonProps>(function HudButton(
  { tone = "action", block = true, index, sub, arrow, selected, className, children, ...props },
  ref,
) {
  const structured = index != null || sub != null || arrow;
  const row = structured || tone === "hero";
  return (
    <MonoButton
      ref={ref}
      variant={tone === "danger" ? "danger" : "secondary"}
      size="lg"
      {...props}
      className={cx(
        "ss-hud-btn",
        `ss-hud-btn--${tone}`,
        block ? "ss-hud-btn--block" : "ss-hud-btn--inline",
        !row && "ss-hud-btn--plain",
        className,
      )}
      data-selected={selected ? "" : undefined}
    >
      {row ? (
        <span className="ss-hud-btn__row">
          {index != null && <span className="ss-hud-btn__idx">{index}</span>}
          {structured ? <span className="ss-hud-btn__label">{children}</span> : children}
          {sub != null && <span className="ss-hud-btn__sub">{sub}</span>}
          {arrow && <span className="ss-hud-btn__arrow" aria-hidden="true" />}
        </span>
      ) : (
        children
      )}
    </MonoButton>
  );
});

/** 斜切毛玻璃面板（主菜单右侧控制台、设置窗口、浮窗框）。 */
export function HudPanel({ className, children, ...props }: ComponentProps<"div">) {
  return (
    <div {...props} className={cx("ss-hud-panel mh-cut", className)}>
      {children}
    </div>
  );
}

/** 带标题的浮窗框：标题（+ 右侧小字）、渐隐分隔线、正文。设置窗口、右侧控制台、所有浮窗都用它。 */
export function HudFrame({
  title,
  meta,
  children,
  className,
  ...props
}: ComponentProps<"div"> & { title: ReactNode; meta?: ReactNode }) {
  return (
    <HudPanel {...props} className={cx("ss-hud-frame", className)}>
      <div className="ss-hud-frame__head">
        <span className="ss-hud-frame__title">{title}</span>
        {meta != null && <span className="ss-hud-frame__meta">{meta}</span>}
      </div>
      <div className="ss-hud-frame__rule" />
      <div className="ss-hud-frame__body">{children}</div>
    </HudPanel>
  );
}

/** 表单行：左标签（中文 + 英文小字 + 说明），右控件。 */
export function HudField({
  label,
  sub,
  hint,
  children,
  className,
}: {
  label: ReactNode;
  sub?: ReactNode;
  hint?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cx("ss-hud-field", className)}>
      <div className="ss-hud-field__text">
        <span className="ss-hud-field__label">{label}</span>
        {sub != null && <span className="ss-hud-field__sub">{sub}</span>}
        {hint != null && <span className="ss-hud-field__hint">{hint}</span>}
      </div>
      <div className="ss-hud-field__control">{children}</div>
    </div>
  );
}

export interface HudTabItem<T extends string = string> {
  value: T;
  label: ReactNode;
  sub?: ReactNode;
  index?: ReactNode;
  disabled?: boolean;
}

/** 纵向页签：一列 row 按钮，选中态由 selected 表达。 */
export function HudTabs<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: readonly HudTabItem<T>[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div role="tablist" aria-orientation="vertical" className={cx("ss-hud-tabs", className)}>
      {items.map((item) => (
        <HudButton
          key={item.value}
          tone="row"
          role="tab"
          aria-selected={item.value === value}
          selected={item.value === value}
          index={item.index}
          sub={item.sub}
          onClick={() => onChange(item.value)}
        >
          {item.label}
        </HudButton>
      ))}
    </div>
  );
}

export interface HudOption<T extends string = string> {
  value: T;
  label: ReactNode;
  disabled?: boolean;
}

/** 下拉。 */
export function HudSelect<T extends string>({
  value,
  options,
  onChange,
  disabled,
  className,
}: {
  value: T;
  options: readonly HudOption<T>[];
  onChange: (value: T) => void;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <Select
      items={options as HudOption<T>[]}
      value={value}
      onValueChange={(next: T | null) => {
        if (typeof next === "string") onChange(next as T);
      }}
      disabled={disabled}
      className={cx("ss-hud-select", className)}
    />
  );
}

/** 开关。label 只做无障碍名（可见标签在 HudField 里）。 */
export function HudSwitch({
  checked,
  onChange,
  disabled,
  label,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  label: string;
}) {
  return <Switch checked={checked} onCheckedChange={(next: boolean) => onChange(next)} disabled={disabled} aria-label={label} />;
}

/** 滑杆：右端显示当前值。 */
export function HudSlider({
  value,
  onChange,
  min = 0,
  max = 100,
  step = 1,
  label,
  disabled,
}: {
  value: number;
  onChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  label: string;
  disabled?: boolean;
}) {
  return (
    <Slider
      value={value}
      onValueChange={(next: number) => onChange(next)}
      min={min}
      max={max}
      step={step}
      thumbLabel={label}
      hideScale
      disabled={disabled}
    />
  );
}

export interface HudInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
  maxLength?: number;
  autoFocus?: boolean;
  onKeyDown?: ComponentProps<"input">["onKeyDown"];
}

/** 单行输入框（monohud Input）：受控值；宽度由外层容器给。 */
export function HudInput({ value, onChange, placeholder, ariaLabel, maxLength, autoFocus, onKeyDown }: HudInputProps) {
  return (
    <Input
      value={value}
      onValueChange={(next: string) => onChange(next)}
      placeholder={placeholder}
      aria-label={ariaLabel}
      maxLength={maxLength}
      autoFocus={autoFocus}
      onKeyDown={onKeyDown}
    />
  );
}

/** 横向页签：内容页切换（信息 / 单位池 / 初始军备）。纵向页签用 HudTabs。 */
export function HudTabBar<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: readonly HudTabItem<T>[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div role="tablist" className={cx("ss-hud-tabbar", className)}>
      {items.map((item) => (
        <MonoButton
          key={item.value}
          role="tab"
          aria-selected={item.value === value}
          data-selected={item.value === value ? "" : undefined}
          disabled={item.disabled}
          className="ss-hud-tab"
          onClick={() => onChange(item.value)}
        >
          <span className="ss-hud-tab__label">{item.label}</span>
          {item.sub != null && <span className="ss-hud-tab__sub">{item.sub}</span>}
        </MonoButton>
      ))}
    </div>
  );
}

export interface HudDataRow {
  label: ReactNode;
  value: ReactNode;
  tone?: "accent" | "ok" | "info" | "warn" | "danger";
}

/** 数据块列表（monohud 的 DataList）：一组「标签 + 值」，每块之间一条虚线。 */
export function HudDataList({ rows, className, ...props }: Omit<ComponentProps<"dl">, "children"> & { rows: HudDataRow[] }) {
  return <DataList rows={rows} className={cx("ss-hud-datalist", className)} {...props} />;
}

export interface HudDossierProps {
  name: ReactNode;
  /** 目录里的 Detail：几行文字 —— 正文、带引号的语录、以「定位：」开头的一行。 */
  detail: string;
  /** 标题右侧的小字（所属分组）。 */
  meta?: ReactNode;
  className?: string;
}

/**
 * 物品简介卡：标题是名字，正文按 介绍 / 语录 / 定位 分块（语录和定位没有就不出）。
 * 外框用 monohud 的 Panel（切角、标题缺口、刻度、角标、斜纹），再叠一层全息投影质感。
 */
export function HudDossier({ name, detail, meta, className }: HudDossierProps) {
  const lines = detail.split("\n").map((line) => line.trim()).filter(Boolean);
  const role = lines.find((line) => line.startsWith("定位："))?.slice(3).trim();
  const quote = lines.find((line) => line.startsWith("“"));
  const intro = lines.filter((line) => line !== quote && !line.startsWith("定位：")).join("\n");
  const rows: HudDataRow[] = [
    { label: "介绍", value: highlightDescription(intro) },
    ...(quote ? [{ label: "语录", value: quote }] : []),
    ...(role ? [{ label: "定位", value: <span className="ss-hud-dossier__role">{role}</span>, tone: "accent" as const }] : []),
  ];
  return (
    <Panel className={cx("ss-hud-dossier", className)} title={name} meta={meta} enter={false}>
      <span className="ss-hud-dossier__scan" aria-hidden="true" />
      <HudDataList rows={rows} />
    </Panel>
  );
}

export interface HudMenuItem {
  key: string;
  label: ReactNode;
  /** 行尾小字（另一种语言） */
  sub?: ReactNode;
  /** hero 主操作 · row 普通条目（默认）· danger 危险操作 */
  tone?: HudTone;
  disabled?: boolean;
  run: () => void;
}

/**
 * 命令菜单（ESC 菜单）：monohud 的 Panel 外框（切角、标题缺口、刻度、角标、斜纹）+ 一列 HudButton。
 * 序号从 01 起按条目顺序编（hero 不编号）；meta / footer 是外框自带的微标签位。
 */
export function HudMenu({
  title,
  meta,
  footer,
  items,
  className,
}: {
  title: ReactNode;
  meta?: ReactNode;
  footer?: [ReactNode, ReactNode?];
  items: readonly HudMenuItem[];
  className?: string;
}) {
  return (
    <Panel className={cx("ss-hud-menu", className)} title={title} meta={meta} footer={footer}>
      {items.map((item, index) => (
        <HudButton
          key={item.key}
          tone={item.tone ?? "row"}
          index={item.tone === "hero" ? undefined : String(index).padStart(2, "0")}
          sub={item.sub}
          arrow
          disabled={item.disabled}
          onClick={item.run}
          style={{ ["--_i" as string]: index }}
        >
          {item.label}
        </HudButton>
      ))}
    </Panel>
  );
}

/** 悬停提示：包住一个可聚焦的控件（monohud 的 Tooltip）。Fluent 的 Tooltip 包 monohud 按钮时不会显示。 */
export function HudTooltip({
  content,
  children,
  side = "top",
}: {
  content: ReactNode;
  children: ReactElement;
  side?: "top" | "bottom" | "left" | "right";
}) {
  return (
    <Tooltip content={content} side={side}>
      {children}
    </Tooltip>
  );
}

export interface HudPortraitProps {
  /** public/ 下的相对路径（走 AssetImage，缺图有占位）。 */
  src: string;
  /** 无障碍名（按钮的 aria-label）。 */
  label: string;
  width?: number;
  height?: number;
  selected?: boolean;
  /** 仅供预览：压暗并叠一把锁。 */
  locked?: boolean;
  /** 这一格自己的主题色（名册里每位指挥官用自己的颜色）；不给就用整页主题色。 */
  accent?: string;
  onClick?: () => void;
  className?: string;
}

/** 头像格：指挥官名册、玩家头像选择。 */
export const HudPortrait = forwardRef<HTMLButtonElement, HudPortraitProps>(function HudPortrait(
  { src, label, width = 56, height = 70, selected, locked, accent, onClick, className, ...props },
  ref,
) {
  return (
    <MonoButton
      ref={ref}
      {...props}
      className={cx("ss-hud-portrait", accent && "ss-hud-accent", className)}
      style={{ width, height, ...(accent ? { ["--_a" as string]: accent } : null) }}
      data-selected={selected ? "" : undefined}
      data-locked={locked ? "" : undefined}
      aria-pressed={selected}
      aria-label={label}
      onClick={onClick}
    >
      <AssetImage path={src} alt="" fit="cover" className="ss-hud-portrait__art" style={{ width: "100%", height: "100%" }} />
      {locked && (
        <span className="ss-hud-portrait__lock" aria-hidden="true">
          <svg width="9" height="11" viewBox="0 0 9 11">
            <path d="M2.2 4.6V3.1a2.3 2.3 0 0 1 4.6 0v1.5" fill="none" stroke="currentColor" strokeWidth="1.1" />
            <rect x="0.9" y="4.4" width="7.2" height="6" rx="1" fill="currentColor" />
          </svg>
        </span>
      )}
    </MonoButton>
  );
});

export interface HudTileProps {
  icon: string;
  label: string;
  /** 给了就在图标右侧显示名字（军备条目）；不给就是纯图标格（单位池）。 */
  text?: ReactNode;
  onClick?: () => void;
  className?: string;
}

/**
 * 图标格：单位池的兵种格、军备条目、遗物入口。
 * HudPortrait / HudTile 都把多余的属性原样透传给按钮：悬停提示的触发器靠这些事件打开提示，
 * 不透传的话提示永远不显示。
 */
export const HudTile = forwardRef<HTMLButtonElement, HudTileProps>(function HudTile({ icon, label, text, onClick, className, ...props }, ref) {
  return (
    <MonoButton ref={ref} {...props} className={cx("ss-hud-tile", text != null && "ss-hud-tile--wide", className)} aria-label={label} onClick={onClick}>
      <AssetImage path={icon} alt="" fit="cover" className="ss-hud-tile__icon" />
      {text != null && <span className="ss-hud-tile__text">{text}</span>}
    </MonoButton>
  );
});

/** 提示框正文：一段消息（左侧主题色竖线）+ 底栏按钮。feedback 在按钮下方挂一行「尖塔反馈表」。 */
export function HudNotice({
  message,
  actions,
  tone = "info",
  feedback = false,
}: {
  message: ReactNode;
  actions?: ReactNode;
  tone?: "info" | "warn" | "danger";
  /** 报错提示：底栏下方再挂一行反馈表链接（showNotice 的每一扇都带）。 */
  feedback?: boolean;
}) {
  return (
    <div className="ss-hud-notice" data-tone={tone}>
      <div className="ss-hud-notice__text">{message}</div>
      {actions != null && <div className="ss-hud-notice__actions">{actions}</div>}
      {feedback && (
        <div className="ss-hud-notice__feedback">
          <FeedbackLink />
        </div>
      )}
    </div>
  );
}
