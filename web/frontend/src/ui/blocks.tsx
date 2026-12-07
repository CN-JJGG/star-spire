import { useId, type KeyboardEvent, type ReactNode } from "react";
import { Button } from "./Button";
import { t } from "../i18n";
import "./blocks.css";

/**
 * 屏幕级区块控件。Kivy 那边 `CardConsole` 一个类同时服务商店与仓库，
 * 迁移时五个代理并行各写了一份，这里收回到唯一的实现上。
 *
 * 度量沿用 slay_command_ui.CardConsole：网格最小宽 220、卡片行高 205、
 * 内边距 10 / 间距 5、头图 38、标题 15、正文 13、操作行 35、页签 42、翻页 32。
 */

export type Quality = "common" | "rare" | "epic" | "legendary" | string;

export function qualityOf(row: { quality?: string }): Quality {
  const q = row.quality ?? "";
  return /^[a-z]+$/.test(q) ? q : "common";
}

export function CardGrid({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`block-grid ${className}`.trim()}>{children}</div>;
}

export function Card({ icon, title, badge, desc, meta, status, actions, quality, selected, disabled, onSelect, layout = "grid", className = "" }: {
  icon?: ReactNode;
  title: ReactNode;
  /** 标题上方的徽章行（slay_room_ui.reward_card 的 badge）。 */
  badge?: ReactNode;
  desc?: ReactNode;
  meta?: ReactNode;
  status?: ReactNode;
  actions?: ReactNode;
  quality?: Quality;
  selected?: boolean;
  disabled?: boolean;
  onSelect?: () => void;
  /** grid = CardGrid 里的 205 高卡片；stack = 事件行；reward = 奖励卡（12 内边距 + 奖励底纹）。 */
  layout?: "grid" | "stack" | "reward";
  /** 屏内特有的尺寸/底纹覆盖（只写布局，不改骨架）。 */
  className?: string;
}) {
  // sc2-panel：皮肤来自 slay_theme.panel()（reward_card 走 panel()、RelicCard 走 frame()），
  // 品质与选中态改的是它那条切角边线，所以在 blocks.css 里覆盖 ::before。
  const cls = ["block-card", "sc2-panel",
    layout === "stack" || layout === "reward" ? "block-card--stack" : "",
    layout === "reward" ? "block-card--reward" : "",
    quality ? `block-card--${quality}` : "", selected ? "is-selected" : "", className].filter(Boolean).join(" ");
  const body = (
    <>
      <header className="block-card__head">
        {icon}
        {badge ? (
          <div className="block-card__titles">
            <span className="block-card__badge">{badge}</span>
            <h3 className="block-card__name">{title}</h3>
          </div>
        ) : <h3 className="block-card__name">{title}</h3>}
      </header>
      {desc == null ? null : <p className="block-card__desc">{desc}</p>}
      {meta == null && status == null ? null : (
        <p className="block-card__meta">
          {meta}
          {status ? <em className="block-card__status">{status}</em> : null}
        </p>
      )}
      {actions ? <div className="block-card__actions">{actions}</div> : null}
    </>
  );
  if (!onSelect) return <article className={cls}>{body}</article>;
  // 卡内 actions 还有按钮，<button> 套 <button> 是非法 HTML，改 article + role/tabIndex 自己补键盘激活。
  return (
    <article
      className={cls + " block-card--pick"}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-pressed={selected}
      aria-disabled={disabled || undefined}
      onClick={(event) => {
        // 子按钮吃掉点击就不选卡片（Kivy RelicCard.on_touch_up 同样先交给子控件，slay_command_ui.py:275-279）。
        if (disabled || (event.target as HTMLElement).closest(".block-card__actions")) return;
        onSelect();
      }}
      onKeyDown={(event) => {
        // 卡内按钮自己处理 Enter/Space；冒泡上来的不算卡片激活。
        if (event.target !== event.currentTarget) return;
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        if (!disabled) onSelect();
      }}
    >
      {body}
    </article>
  );
}

export function SearchField({ value, onChange, placeholder, className = "", ariaLabel, autoFocus = false }: {
  value: string; onChange: (next: string) => void; placeholder: string;
  className?: string; ariaLabel?: string; autoFocus?: boolean;
}) {
  return (
    <input
      className={`block-search sc2-field ${className}`.trim()}
      value={value}
      placeholder={placeholder}
      aria-label={ariaLabel ?? placeholder}
      autoFocus={autoFocus}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

export function Pagination({ page, pages, onChange, labels = { prev: t("block.prev"), next: t("block.next") } }: {
  page: number; pages: number; onChange: (next: number) => void;
  /** 翻页按钮文案（调用方传 t() 结果）；不传保持中文默认，未迁的屏还吃默认值。 */
  labels?: { prev: string; next: string };
}) {
  return (
    <div className="block-pages">
      <Button disabled={page <= 0} onClick={() => onChange(page - 1)}>{labels.prev}</Button>
      <span className="block-pages__counter">{page + 1} / {pages}</span>
      <Button disabled={page >= pages - 1} onClick={() => onChange(page + 1)}>{labels.next}</Button>
    </div>
  );
}

/** 两轴都收：默认 .block-tabs 是纵排、--h 是横排，用户按哪个方向都该动。 */
const TAB_STEP: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

export function Tabs({ items, active, onChange, vertical = false, horizontal = false, className = "", label = t("block.label"), panelId }: {
  items: { id: string; label: string; meta?: string }[];
  active: string;
  onChange: (id: string) => void;
  vertical?: boolean;
  horizontal?: boolean;
  className?: string;
  /** tablist 的可访问名（读屏念成「<label> 标签组」）；不传就是「分类」。 */
  label?: string;
  /** 受控面板的 id：传了才写 aria-controls —— 面板在调用方渲染，这里不编一个不存在的 id。 */
  panelId?: string;
}) {
  const auto = useId();
  const tabId = (id: string) => `${auto}-tab-${id}`;
  const cls = ["block-tabs", vertical ? "block-tabs--v" : horizontal ? "block-tabs--h" : "", className].filter(Boolean).join(" ");
  // Kivy 的 Button 自带键盘触发，这里补等价物：方向键移焦点并切换（WAI-ARIA tabs 的 roving tabindex）。
  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = TAB_STEP[event.key];
    const target =
      step === undefined
        ? event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : -1
        : (index + step + items.length) % items.length;
    if (target < 0 || !items[target]) return;
    event.preventDefault();
    onChange(items[target].id);
    document.getElementById(tabId(items[target].id))?.focus();
  };
  return (
    <nav
      className={cls}
      role="tablist"
      aria-label={label}
      aria-orientation={vertical ? "vertical" : horizontal ? "horizontal" : undefined}
    >
      {items.map((item, index) => (
        <Button
          key={item.id}
          id={tabId(item.id)}
          className="block-tab"
          variant={item.id === active ? "primary" : "default"}
          onClick={() => onChange(item.id)}
          onKeyDown={(event) => onKeyDown(event, index)}
          role="tab"
          aria-selected={item.id === active}
          aria-controls={panelId}
          tabIndex={item.id === active ? 0 : -1}
        >
          <span className="block-tab__label">{item.label}</span>
          {item.meta ? <span className="block-tab__meta">{item.meta}</span> : null}
        </Button>
      ))}
    </nav>
  );
}

export function LockBanner({ text }: { text: string }) {
  return <p className="block-lock">{text}</p>;
}

export function Empty({ text }: { text: string }) {
  return <p className="block-empty">{text}</p>;
}

/** 受控输入行：slay_display.open_settings 的 field() —— 标签在上，输入高 32、边框 edge、focus 转 accent。 */
export function Field({ label, hint, value, onChange, type = "text", disabled = false, options, placeholder, min, max, step, ariaLabel, className = "", onKeyDown, onBlur }: {
  label?: string;
  hint?: string;
  value: string;
  onChange: (next: string) => void;
  type?: "text" | "number" | "range";
  disabled?: boolean;
  /** 传了就渲染 <select>（Spinner 的替身），否则渲染 <input>。 */
  options?: { value: string; label: string }[];
  placeholder?: string;
  min?: number;
  max?: number;
  step?: number;
  /** 没有可见标签时的可访问名（例如计数控件把标签留在行首）。 */
  ariaLabel?: string;
  className?: string;
  onKeyDown?: (event: KeyboardEvent<HTMLInputElement>) => void;
  onBlur?: () => void;
}) {
  const auto = useId();
  const id = `field-${auto}`;
  const hintId = hint ? `${id}-hint` : undefined;
  const shared = {
    id,
    // 皮肤（底色/边线/focus/禁用）走 .sc2-field（slay_theme.py:60-78 的 text_field），这里只留几何。
    className: "block-field__control sc2-field",
    disabled,
    "aria-describedby": hintId,
    "aria-label": label ? undefined : ariaLabel,
  };
  return (
    <div className={`block-field ${className}`.trim()}>
      {label ? <label className="block-field__label" htmlFor={id}>{label}</label> : null}
      {options ? (
        <select {...shared} value={value} onChange={(event) => onChange(event.target.value)}>
          {options.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
      ) : (
        <input
          {...shared}
          type={type}
          value={value}
          placeholder={placeholder}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          onBlur={onBlur}
        />
      )}
      {hint ? <span className="block-field__hint" id={hintId}>{hint}</span> : null}
    </div>
  );
}

/** 受控开关：Kivy CheckBox 行（宽 44），标签在控件右侧。 */
export function Toggle({ checked, onChange, label, hint, disabled = false, className = "" }: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  hint?: string;
  disabled?: boolean;
  className?: string;
}) {
  const auto = useId();
  const hintId = hint ? `toggle-${auto}-hint` : undefined;
  return (
    <label className={["block-toggle", disabled ? "is-disabled" : "", className].filter(Boolean).join(" ")}>
      <input
        type="checkbox"
        role="switch"
        className="block-toggle__input"
        checked={checked}
        disabled={disabled}
        aria-checked={checked}
        aria-describedby={hintId}
        onKeyDown={(event) => {
          // 原生 checkbox 只认 Space；Enter 是键盘用户的常见第二选择。
          if (event.key !== "Enter") return;
          event.preventDefault();
          onChange(!checked);
        }}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="block-toggle__label">{label}</span>
      {hint ? <span className="block-toggle__hint" id={hintId}>{hint}</span> : null}
    </label>
  );
}
