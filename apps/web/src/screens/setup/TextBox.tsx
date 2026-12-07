import { Input, makeStyles } from "@fluentui/react-components";
import { useState } from "react";

/**
 * BridgeWindow.xaml:333-344 —— 选角页的 TextBox：
 * Background #071320 · Border #3D6585 · 圆角 3 · FontSize 13.5 · Foreground #EAF6FF · CaretBrush #8AE3FF；
 * 悬停边框 #63A3CC，键盘聚焦 #7DE0FF + 底色 #0B1C2E（IsMouseOver / IsKeyboardFocused 两个触发器）。
 * 三态用内联 style 给，避免 Griffel 的嵌套选择器写法在本工程的类型下不可用。
 */
const useStyles = makeStyles({
  box: { borderRadius: "3px" },
  /** 暂存框 + 新建预设框共用：Padding 保持 XAML 的 8,1 */
  field: { width: "100%" },
});

export function TextBox({
  value,
  onChange,
  width,
  /** BridgeWindow.xaml:389/394 —— Height 30（含 1px 边框）。 */
  height = 30,
  placeholder,
  ariaLabel,
  maxLength,
}: {
  value: string;
  onChange: (value: string) => void;
  width?: number | string;
  height?: number;
  placeholder?: string;
  ariaLabel?: string;
  maxLength?: number;
}) {
  const s = useStyles();
  const [hover, setHover] = useState(false);
  const [focus, setFocus] = useState(false);
  return (
    <Input
      className={s.box}
      value={value}
      placeholder={placeholder}
      maxLength={maxLength}
      aria-label={ariaLabel}
      onChange={(_, d) => onChange(d.value)}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      onFocus={() => setFocus(true)}
      onBlur={() => setFocus(false)}
      style={{
        width,
        height,
        /** Fluent 的 Input 自带 min-height 32，会把 XAML 的 Height=30 顶回去 */
        minHeight: 0,
        background: focus ? "#0b1c2e" : "#071320",
        borderColor: focus ? "#7de0ff" : hover ? "#63a3cc" : "#3d6585",
      }}
      input={{ style: { height: `${height - 2}px`, padding: "0 8px", fontSize: "13.5px", color: "#eaf6ff" } }}
    />
  );
}

export { useStyles as textBoxStyles };
