/**
 * 商店屏自己的三个控件：浮窗里的可选行、筛选输入框、筛选下拉。
 *
 * 指挥官控件层（ui/commander）没有列表行 / 输入 / 下拉，二级窗里又不能混 Fluent 与旧控件，
 * 所以补在这里；样式在 shop.css 的 .sh-row / .sh-input / .sh-select，颜色与尺寸只走 --ck-* 令牌。
 */
import { forwardRef, type ReactNode } from "react";

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

/** 可选行：点一下选中；选中态由 data-selected 表达（行首主题色竖条 + 描边）。 */
export function OptionRow({
  selected,
  onClick,
  children,
  className,
}: {
  selected?: boolean;
  onClick: () => void;
  children: ReactNode;
  className?: string;
}) {
  return (
    <button type="button" className={cx("sh-row", className)} data-selected={selected ? "true" : undefined} aria-pressed={selected} onClick={onClick}>
      {children}
    </button>
  );
}

/** 单行筛选输入框；宽度由外层容器给。 */
export const FilterInput = forwardRef<HTMLInputElement, {
  value: string;
  onChange: (value: string) => void;
  ariaLabel?: string;
  className?: string;
}>(function FilterInput({ value, onChange, ariaLabel, className }, ref) {
  return (
    <input
      ref={ref}
      type="text"
      className={cx("sh-input", className)}
      value={value}
      aria-label={ariaLabel}
      onChange={(event) => onChange(event.target.value)}
    />
  );
});

/** 筛选下拉：一组互斥的选项。 */
export function FilterSelect({
  value,
  options,
  onChange,
  ariaLabel,
  className,
}: {
  value: string;
  options: readonly string[];
  onChange: (value: string) => void;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <select className={cx("sh-select", className)} value={value} aria-label={ariaLabel} onChange={(event) => onChange(event.target.value)}>
      {options.map((option) => (
        <option key={option} value={option}>
          {option}
        </option>
      ))}
    </select>
  );
}
