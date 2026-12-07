import { makeStyles, mergeClasses } from "@fluentui/react-components";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { SettingsTab, SettingsTabSelected } from "../../ui";

/**
 * SettingsStyles.xaml:3-51 的三件表单控件 —— 下拉框 / 复选框 / 滑块。
 * 全仓只有设置页用它们，所以留在屏目录；皮肤一律走 src/ui 已导出的行皮肤与 CommandSkin 规则。
 */

/* ───────────── SettingsStyles.xaml:13-33 ComboBox ───────────── */

const useCombo = makeStyles({
  wrap: { position: "relative", display: "block" },
  /** :14-15 —— Foreground #DAEEF9 · MinHeight 32 · row-normal 底 */
  box: {
    minHeight: "32px",
    width: "100%",
    padding: "0 32px 0 14px",
    justifyContent: "flex-start",
    color: "#daeef9",
    fontSize: "inherit",
  },
  /** :19 —— 右侧 #A4D9F6 的三角，Margin 0,0,14,0 */
  arrow: {
    position: "absolute",
    right: "14px",
    top: "50%",
    width: 0,
    height: 0,
    marginTop: "-2px",
    borderLeft: "5px solid transparent",
    borderRight: "5px solid transparent",
    borderTop: "5px solid #a4d9f6",
  },
  /** :25-28 —— 弹层 Background #071421 · Border #416985 · Padding 2 · MaxHeight 236 */
  popup: {
    position: "absolute",
    left: 0,
    right: 0,
    top: "100%",
    zIndex: 10,
    maxHeight: "236px",
    overflowY: "auto",
    background: "#071421",
    border: "1px solid #416985",
    padding: "2px",
    display: "flex",
    flexDirection: "column",
  },
  /** :3-4 —— ComboBoxItem：Foreground #C4D9E6 · Padding 12,6；悬停转白 */
  item: {
    minHeight: "0",
    /** :4 —— Padding 12,6 + 13.5px 文字行高 1.321（= WPF ComboBoxItem 的 30 高） */
    lineHeight: 1.321,
    padding: "6px 12px",
    justifyContent: "flex-start",
    color: "#c4d9e6",
    cursor: "pointer",
    ":hover": { color: "#ffffff" },
  },
});

/**
 * OptionsDialog.cs:37-40 的 ComboBox。
 * 调用方常写成 `onChange={(v) => setDraft({...})}` —— 花括号让它的返回值漏出来；
 * 本组件拿去当事件处理器时就会把 Promise / boolean 当「新值」再调一次，所以这里只认真的字符串。
 */
export function Combo<T extends string>({
  value,
  choices,
  title,
  onChange: emit,
  disabled,
}: {
  value: T;
  choices: readonly T[];
  title: (value: T) => string;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  const onChange = (next: unknown) => {
    if (typeof next === "string") emit(next as T);
  };
  const s = useCombo();
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);

  /** WPF 的 Popup 点外面就关（StaysOpen 默认 false） */
  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [open]);

  return (
    <div className={s.wrap} ref={wrap}>
      <SettingsTab
        conformity
        className={s.box}
        disabled={disabled}
        // SettingsStyles.xaml:31 —— IsEnabled=False 时整块 Opacity .47
        style={disabled ? { opacity: 0.47 } : undefined}
        onClick={() => setOpen((current) => !current)}
      >
        {title(value)}
        <span className={s.arrow} />
      </SettingsTab>
      {open && !disabled && (
        <div className={s.popup} role="listbox">
          {choices.map((choice) =>
            choice === value ? (
              <SettingsTabSelected conformity key={choice} className={s.item} onClick={() => {
                onChange(choice);
                setOpen(false);
              }}>
                {title(choice)}
              </SettingsTabSelected>
            ) : (
              <SettingsTab conformity key={choice} className={s.item} onClick={() => {
                onChange(choice);
                setOpen(false);
              }}>
                {title(choice)}
              </SettingsTab>
            ),
          )}
        </div>
      )}
    </div>
  );
}

/* ───────────── SettingsStyles.xaml:34-40 CheckBox ───────────── */

const useCheck = makeStyles({
  /** :35 —— Foreground #D5EAF8 · Cursor Hand */
  root: { position: "relative", display: "flex", alignItems: "center", color: "#d5eaf8", cursor: "pointer" },
  input: { position: "absolute", width: 0, height: 0, opacity: 0, pointerEvents: "none" },
  /** :37 —— 18×18 · Border #4D8BB0 · Background #071019 */
  frame: { width: "18px", height: "18px", flex: "none", border: "1px solid #4d8bb0", background: "#071019", display: "block" },
  /** :38 —— IsKeyboardFocused 时边框转白 */
  focused: { border: "1px solid #ffffff" },
  /** :37 —— 对勾 Stroke #8EE3FF · StrokeThickness 2 */
  tick: { display: "block", width: "18px", height: "18px" },
  tickPath: { fill: "none", stroke: "#8ee3ff", strokeWidth: 2 },
  /** :37 —— ContentPresenter Margin 9,0,0,0 */
  text: { margin: "0 0 0 9px" },
});

/** OptionsDialog.cs:42 的 CheckBox —— Margin 4,12,0,4 由调用方给。 */
export function Check({
  checked,
  label,
  onChange,
  disabled,
  className,
}: {
  checked: boolean;
  label: string;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  className?: string;
}) {
  const s = useCheck();
  const [focused, setFocused] = useState(false);
  return (
    <span className={mergeClasses(s.root, className)}>
      <input
        type="checkbox"
        className={s.input}
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.currentTarget.checked)}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
      />
      <span className={mergeClasses(s.frame, focused && s.focused)}>
        {checked && (
          <svg className={s.tick} viewBox="0 0 18 18" aria-hidden>
            <path className={s.tickPath} d="M3 8 L7 12 L14 4" />
          </svg>
        )}
      </span>
      <span className={s.text}>{label}</span>
    </span>
  );
}

/* ───────────── SettingsStyles.xaml:41-51 Slider ───────────── */

/**
 * :44-47 —— 轨道 5px #07121C / 边 #335D76 · 已选段 3px #3DA9E0 · 拇指 16×16 圆 #194663 + #68D7FF 2px。
 * 伪元素只能写成普通 CSS：Griffel 按选择器分段，\`::-webkit-slider-thumb\` 会被拆成非法声明而整条丢掉。
 */
const BAR_CSS = `
.ss-bar { appearance: none; -webkit-appearance: none; display: block; width: 100%; height: 26px; margin: 0; padding: 0; background: transparent; cursor: pointer; }
.ss-bar::-webkit-slider-runnable-track { height: 5px; border: 1px solid #335d76; background: linear-gradient(#3da9e0, #3da9e0) 0 center / var(--fill) 3px no-repeat, #07121c; }
.ss-bar::-webkit-slider-thumb { appearance: none; -webkit-appearance: none; width: 16px; height: 16px; margin-top: -6.5px; border: 2px solid #68d7ff; border-radius: 8px; background: #194663; }
.ss-bar::-moz-range-track { height: 5px; border: 1px solid #335d76; background: #07121c; }
.ss-bar::-moz-range-progress { height: 3px; background: #3da9e0; }
.ss-bar::-moz-range-thumb { width: 16px; height: 16px; border: 2px solid #68d7ff; border-radius: 8px; background: #194663; }
`;

/** OptionsDialog.cs:47 的 Slider —— Minimum 0 · Maximum 100 · TickFrequency 1（IsSnapToTickEnabled） */
export function Bar({ value, onChange, disabled }: { value: number; onChange: (value: number) => void; disabled?: boolean }) {
  return (
    <>
      <style>{BAR_CSS}</style>
      <input
        type="range"
        className="ss-bar"
        min={0}
        max={100}
        step={1}
        value={value}
        disabled={disabled}
        style={{ "--fill": value + "%" } as CSSProperties}
        // 不写花括号包一层：onChange 是 setState 的 updater 时，花括号会让 value 的 updater 把函数当成新值存进去
        onChange={(event) => onChange(Number(event.currentTarget.value))}
      />
    </>
  );
}
