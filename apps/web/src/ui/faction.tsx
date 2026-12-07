import { makeStyles, mergeClasses, shorthands } from "@fluentui/react-components";
import type { CSSProperties } from "react";
import { ActionButton, type ActionProps } from "./actions";
import { SkinStack } from "./Skin";

/**
 * 一个源码控件 = 一个导出组件。这个文件放 PORT-CONTRACT §8.2 新增的两枚按钮与那条细进度条。
 * 行号指 基线源代码/Desktop/ 下的文件。
 */

const useFaction = makeStyles({
  /** Facility.cs:76-87 + :68-74 —— MinHeight 31 · Padding 10,4 · AliceBlue · SemiBold · Cursor Hand */
  root: {
    minHeight: "31px",
    padding: "4px 10px",
    color: "aliceblue",
    fontWeight: "600",
    cursor: "pointer",
    ...shorthands.border("0"),
    background: "transparent",
    ...shorthands.borderRadius("0"),
    minWidth: "0",
    height: "auto",
    ":hover": { color: "#ffffff" },
  },
  /** Facility.cs:62-64 —— 禁用时整块 Opacity .45 */
  disabled: { opacity: "0.45" },
});

/**
 * Facility.cs:42-87 —— 阵营按钮：`<prefix>-btn-up` / `-btn-over` 两态皮肤，内容居中。
 * @param skin 肤态：`<前缀>-btn-up` / `<前缀>-btn-over`，前缀是阵营（terran / protoss / swarm / infested / dominion），
 *             默认 WPF Button 则给 "up" / "over"（BridgeWindow.xaml:13-14）。
 * @param contentStyle 内容框（模板里 ContentPresenter 的 Margin）—— 与 WPF 一样，Margin 叠在 Padding 之上，
 *                     不并进壳的 padding（并进去会让外框尺寸变，皮肤跟着挪）。
 */
export function FactionButton({ skin, contentStyle, style, ...props }: ActionProps & { skin: string; contentStyle?: CSSProperties }) {
  const s = useFaction();
  return (
    <ActionButton
      {...props}
      style={style}
      contentStyle={contentStyle}
      skin={<SkinStack up={skin} />}
      className={mergeClasses(s.root, props.disabled && s.disabled, props.className)}
    />
  );
}

const useDefault = makeStyles({
  /**
   * BridgeWindow.xaml:11-15 隐式 Button 样式 —— Padding 18,10 · Margin 0,0,6,0 ·
   * Foreground #E6F5FF（禁用 #8999A4，皮肤同时切 disabled 态）。
   */
  root: {
    padding: "10px 18px",
    margin: "0 6px 0 0",
    color: "var(--ss-button-fg)",
    cursor: "pointer",
    ...shorthands.border("0"),
    background: "transparent",
    ...shorthands.borderRadius("0"),
    minWidth: "0",
    height: "auto",
  },
  disabled: { color: "var(--ss-button-fg-disabled)" },
});

/** BridgeWindow.xaml:11-15 —— 没写 Style 的默认按钮（蓝色 taskbarsmall 皮肤，disabled 态有独立贴图）。 */
export function DefaultAction({ conformity: _conformity, ...props }: ActionProps & { conformity?: boolean }) {
  const s = useDefault();
  return (
    <ActionButton
      {...props}
      skin={<SkinStack up="up" over="over" down="down" disabled={props.disabled} />}
      // 调用点常把 makeStyles 的样式对象直接塞进 style（settings/controls.tsx、shop/index.tsx）；
      // Griffel 类名是字符串，React 认不了 —— 落成 className，否则连按钮的尺寸都丢了。
      className={mergeClasses(s.root, props.disabled && s.disabled, typeof props.style === "string" ? props.style : undefined, props.className)}
      style={typeof props.style === "string" ? undefined : props.style}
    />
  );
}

const useBar = makeStyles({
  /**
   * Facility.cs:422-426 / :498 —— 细进度条：高 6 或 5 · 圆角 0 · 无边框 ·
   * 前景 accent（调用方给）· 背景 #122622（感染点数）/ #161A24（等级）。
   */
  track: {
    position: "relative",
    width: "100%",
    overflow: "hidden",
    ...shorthands.borderRadius("0"),
    ...shorthands.border("0"),
  },
  fill: { height: "100%", transitionProperty: "width", transitionDuration: "120ms" },
});

/**
 * Facility.cs:422-426 —— WPF 的 ProgressBar。Fluent 的 ProgressBar 只认 medium/large
 * 两档厚度，这里要的是精确 6px / 5px，所以自己画一条；role/aria-valuenow 保留。
 */
export function ProgressBar({
  value,
  max = 100,
  height = 6,
  color,
  track = "#122622",
  label,
}: {
  value: number;
  max?: number;
  height?: number;
  /** Foreground = accent（各阵营色） */
  color: string;
  /** Background：感染点数 #122622、等级 #161A24 */
  track?: string;
  label?: string;
}) {
  const s = useBar();
  const ratio = max > 0 ? Math.min(1, Math.max(0, value / max)) : 0;
  return (
    <div
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      aria-label={label}
      className={s.track}
      style={{ height: height + "px", background: track, margin: "0 4px 8px" }}
    >
      <div className={s.fill} style={{ width: ratio * 100 + "%", background: color }} />
    </div>
  );
}
