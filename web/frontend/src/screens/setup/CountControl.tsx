import { Button } from "../../ui/Button";
import { Field } from "../../ui/blocks";
import { t } from "../../i18n";

/**
 * count_control（slay_setup_layout.py:2）：预设按钮 + 输入框（宽 78）+ 范围提示（宽 110，字号 12），
 * 行高 36、间距 8；预设按钮把值夹到 bounds 内，输入框失焦时按 bounds 夹一次。
 * 输入框与范围提示走 ui/blocks 的 Field（hint 内联在本行），按钮走 Button。
 */
export function CountControl({ label, value, onChange, presets, min, max }: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  presets: readonly number[];
  min: number;
  max: number;
}) {
  const clamp = (n: number) => Math.max(min, Math.min(max, n));
  return (
    <div className="setup__field">
      <span className="setup__label">{label}</span>
      <div className="setup__count">
        {presets.map((preset) => (
          <Button key={preset} onClick={() => onChange(String(clamp(preset)))}>
            {clamp(preset)}
          </Button>
        ))}
        <Field
          className="setup__num"
          ariaLabel={label}
          type="number"
          value={value}
          hint={`${t("setup.count.range")}${min}—${max}`}
          onChange={(next) => onChange(next.replace(/[^0-9]/g, ""))}
          onBlur={() => onChange(String(clamp(value === "" ? min : Number(value))))}
        />
      </div>
    </div>
  );
}
