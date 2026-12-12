import { Button, makeStyles, mergeClasses } from "@fluentui/react-components";
import { Fragment, type CSSProperties, type ReactNode } from "react";
import { AssetImage, CommandSkin } from "../../ui";
import { highlightDescription } from "../../ui/textHighlights";
import { itemArt, parseScene, rankColor } from "./scene";

/**
 * story 屏的公共件：场景正文（Encounter.cs:82-111）、物品图标（Market.cs:115-125）、
 * 品级色（Market.cs:75）与阵营皮肤前缀。encounter / 奖励卡简报共用这一份。
 */

/** 纯逻辑在 scene.ts；这里转发，屏幕仍然只 import parts。 */
export { field, itemArt, parseScene, rankColor, skinPrefix } from "./scene";
export type { SceneRun } from "./scene";

const useScene = makeStyles({
  /** Market.cs:77-78 CardText —— Margin 3,2 · TextWrapping Wrap。 */
  /** span + display:block：正文会放进 Button / span 里，div 会触发 React 的 DOM 嵌套告警。 */
  root: { display: "block", margin: "2px 3px", lineHeight: 1.6, whiteSpace: "pre-wrap", overflowWrap: "break-word" },
  /** Encounter.cs:107 Hyperlink：内联文字链接，不是控件（源码里也是 Run + Hyperlink，不是 Button）。 */
  ref: {
    display: "inline",
    pointerEvents: "auto",
    padding: 0,
    margin: 0,
    border: "none",
    background: "none",
    font: "inherit",
    color: "inherit",
    textDecoration: "underline",
    cursor: "pointer",
    ":hover": { backgroundColor: "color-mix(in oklab, currentColor 16%, transparent)", textShadow: "0 0 9px currentColor" },
    ":focus-visible": { outline: "1px solid currentColor", outlineOffset: "2px" },
  },
});

/** Encounter.cs:82-111 —— 事件正文富文本。 */
export function EventText({
  markup,
  size,
  onRef,
  style,
}: {
  markup: string;
  size: number;
  onRef?: (key: string) => void;
  style?: CSSProperties;
}) {
  const s = useScene();
  const runs = parseScene(markup);
  const shaken = runs.some((run) => run.shake && run.text.length > 0);
  return (
    <span className={s.root} style={{ fontSize: size, color: "#F0F8FF", ...style }}>
      {/* Encounter.cs:94-104 —— 每个字一个 Y 抖动，相位 (序号*37)%100ms；无动画时是普通文字。 */}
      {shaken && (
        <style>{"@keyframes ss-scene-shake{from{transform:translateY(-0.85px)}to{transform:translateY(0.85px)}}"}</style>
      )}
      {runs.map((run, i) => {
        const body = run.shake
          ? Array.from(run.text).map((glyph, j) => (
              <span
                key={j}
                style={{
                  display: "inline-block",
                  animation: "ss-scene-shake 100ms linear infinite alternate",
                  animationDelay: `${(j * 37) % 100}ms`,
                }}
              >
                {glyph}
              </span>
            ))
          : run.color || run.ref ? run.text : highlightDescription(run.text);
        const color = run.color ? { color: run.color } : undefined;
        if (!run.ref || !onRef) {
          return (
            <Fragment key={i}>
              <span style={color}>{body}</span>
            </Fragment>
          );
        }
        const key = run.ref;
        return (
          // Encounter.cs:107 的 Hyperlink：正文里的可点词，不带按钮外观
          <button
            key={i}
            type="button"
            className={s.ref}
            style={{ border: "none", padding: 0, font: "inherit", ...color }}
            title={`查看${run.text}详情`}
            onClick={(event) => {
              event.stopPropagation();
              onRef(key);
            }}
          >
            {body}
          </button>
        );
      })}
    </span>
  );
}

const useItemIcon = makeStyles({
  /** Market.cs:115-125 —— 1.5px 品级描边、#0B141D 底、CornerRadius 2、Margin 3。 */
  root: {
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    flexShrink: 0,
    margin: "3px",
    background: "#0B141D",
    /** Griffel 的 borderStyle / borderWidth 单属性类型在本仓库解析成 undefined，用 border 简写 */
    border: "1.5px solid #0B141D",
    borderRadius: "2px",
    overflow: "hidden",
  },
});

/** Market.cs:115-125 —— 带品级边框的物品图标（未拥有时灰化 + 0.62 不透明）。 */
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
  const s = useItemIcon();
  return (
    <span
      className={s.root}
      style={{
        width: size,
        height: size,
        borderColor: owned ? rankColor(quality) : "#4A6274",
        opacity: owned ? 1 : 0.62,
      }}
    >
      {icon ? (
        <AssetImage
          path={itemArt(icon)}
          fit="contain"
          style={{ width: "100%", height: "100%", filter: owned ? undefined : "grayscale(1)" }}
        />
      ) : null}
    </span>
  );
}

const useDefaultAction = makeStyles({
  /**
   * OptionsDialog.cs:14 的 ActionButton = 隐式 Button 皮肤（BridgeWindow.xaml:11-15：CommandSkin
   * up/over/down/disabled + Foreground #E6F5FF / 禁用 #8999A4）+ Height 34 · Padding 12,3 · Margin 3。
   * src/ui 的 DefaultAction（ui/faction.tsx）是 xaml:11-15 的 Padding 18,10 规格，不是这一件，故本地保留。
   */
  root: {
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    padding: "3px 12px",
    margin: "3px",
    height: "34px",
    border: "none",
    background: "transparent",
    color: "#E6F5FF",
    fontFamily: "var(--ss-font)",
    fontSize: "var(--ss-font-size)",
    borderRadius: 0,
    minWidth: 0,
    cursor: "pointer",
  },
  disabled: { color: "#8999A4", cursor: "default" },
  label: { position: "relative" },
});

/**
 * 源码里所有 `ActionButton(label, action)`（OptionsDialog.cs:14）的皮肤。
 * 用 :hover / :active / [disabled] 伪类出 up/over/down/disabled 四态：
 * Fluent v9 不调用函数型 children（slot 渲染会把它丢掉），所以这里只给普通节点。
 */
export function DefaultAction({
  children,
  disabled,
  onClick,
  className,
  style,
}: {
  children?: ReactNode;
  disabled?: boolean;
  onClick?: () => void;
  className?: string;
  style?: CSSProperties;
}) {
  const s = useDefaultAction();
  return (
    <Button
      appearance="transparent"
      disabled={disabled}
      onClick={onClick}
      className={mergeClasses(s.root, disabled && s.disabled, className)}
      style={style}
    >
      <CommandSkin state="up" />
      <span className={s.label}>{children}</span>
    </Button>
  );
}

/** Encounter.cs:184-186 —— Key.D1…D9 取「第 n 个按钮」，按键位而不是先过滤可用项。 */
export function digitOf(key: string): number {
  return /^[1-9]$/.test(key) ? Number(key) - 1 : -1;
}
