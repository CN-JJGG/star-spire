import { Button, makeStyles, mergeClasses, shorthands, type ButtonProps } from "@fluentui/react-components";
import { createElement, type CSSProperties, type ReactNode } from "react";
import type * as React from "react";
import { S } from "./px";
import { CommandSkin, PlateStack, SkinStack } from "./Skin";

/**
 * 一个源码控件 = 一个导出组件（AGENTS.md「硬规则」）。
 * 外壳用 makeStyles 按 XAML Setter 写死尺寸与颜色，贴图用三层叠图（Skin.tsx 的 SkinStack / PlateStack），
 * hover / 按下 / 键盘焦点由 styles/base.css 的 .ss-skin 规则切换 —— WPF 的
 * IsMouseOver / IsPressed / IsKeyboardFocused 触发器在浏览器里就是这三个伪类。
 * **不要**给 Button 传函数 children：Fluent v9 不会把函数当 render-prop 调用。
 * 行号一律指 基线源代码/Desktop/ 下的文件。
 */

/**
 * 仅供尚未迁移的旧调用点：控件已不再回调 children（Fluent 不调用函数 children），
 * 状态一律走 .ss-skin 伪类。新代码不要用它。
 * @deprecated
 */
export type RenderArgs = { state: { hovered: boolean; pressed: boolean; focused: boolean }; disabled: boolean };

/**
 * 所有贴皮控件的公共 props。
 * 按「按钮」那一支收窄：Fluent 的 ButtonProps 是按钮 / 链接两套重载的联合，
 * 联合里同时带 onClick 与自定义 children 时两组签名都选不中，所以屏幕侧统一用这份类型。
 */
export type ActionProps = Omit<ButtonProps, "children" | "as"> &
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    children?: ReactNode;
    /** 「圆角 0、贴合容器」的开关（调用点沿用它标记行内按钮）；光栅皮肤本就不带圆角，控件收下不往下传 */
    conformity?: boolean;
  };

/**
 * 只给内核用：把 Fluent Button 收窄成「按钮」这一支。
 * 这里刻意不写 ButtonProps —— 它是按 `as` 分派的联合，直接取交集会退化成 never。
 */
interface ButtonOnlyProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  as?: "button";
  appearance?: "secondary" | "primary" | "outline" | "subtle" | "transparent";
  "data-disabled"?: string;
  "data-no-down"?: string;
}
type ButtonOnly = React.FC<ButtonOnlyProps>;

/**
 * 贴皮控件的内核：所有皮肤与状态层都走这里 —— 只此一处对 Fluent 的联合类型收窄。
 * 屏幕与各控件里不要复制任何类型断言。
 */
export function ActionButton(
  props: Omit<ActionProps, "children"> & {
    skin: ReactNode;
    children?: ReactNode;
    /** 内容框的额外 Margin（WPF 模板里 ContentPresenter 的 Margin 叠在 Padding 上，不并进壳） */
    contentStyle?: CSSProperties;
  },
) {
  const { skin, className, disabled, children, contentStyle, ...rest } = props;
  return createElement(Button as unknown as ButtonOnly, {
    ...(rest as ButtonOnlyProps),
    as: "button",
    appearance: "transparent",
    disabled,
    className: mergeClasses("ss-skin", className),
    "data-disabled": disabled ? "" : undefined,
    // 没有 down 层的控件（NodeButton / PlayerAction）：按下时由 base.css 保持 over 层
    "data-no-down": props.skin === null ? "" : undefined,
    children: (
      <>
        {skin}
        <span className="ss-skin-label" style={contentStyle}>
          {children}
        </span>
      </>
    ),
  });
}


const useShell = makeStyles({
  /** 按钮壳：结构与颜色由各 XAML Setter 覆盖 */
  base: S({
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    border: "none",
    background: "transparent",
    color: "var(--ss-button-fg)",
    fontFamily: "var(--ss-font)",
    fontSize: "var(--ss-font-size)",
    minWidth: "0",
    height: "auto",
    ...shorthands.borderRadius("0"),
  }),
  disabledOpacity: S({ opacity: "var(--ss-disabled-opacity)" }),
  label: S({ position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "inherit" }),
});

const useMediumRoot = makeStyles({
  /** BridgeWindow.xaml:16-17 —— Padding 9,4 · Margin 0,0,3,0 · MinWidth 62 */
  root: S({ padding: "4px 9px", margin: "0 3px 0 0", minWidth: "62px" }),
});

function MediumButton({ file, className, ...props }: ActionProps & { file: string }) {
  const s = useMediumRoot();
  const shell = useShell();
  return (
    <ActionButton
      {...props}
      skin={
        <PlateStack up={`${file}_up.png`} over={`${file}_over.png`} down={`${file}_down.png`} />
      }
      className={mergeClasses(shell.base, s.root, props.disabled && shell.disabledOpacity, className)}
    />
  );
}

/** BridgeWindow.xaml:16 —— 橙色（军费）操作钮（mediumorangebutton_*）。 */
export function GoldAction(props: ActionProps) {
  return <MediumButton file="mediumorangebutton" {...props} />;
}

/** BridgeWindow.xaml:17 —— 蓝色操作钮（mediumbluebutton_*）。 */
export function BlueAction(props: ActionProps) {
  return <MediumButton file="mediumbluebutton" {...props} />;
}

const useMini = makeStyles({
  /**
   * BridgeWindow.xaml:345 —— Padding 9,3 · Margin 0,0,3,0 · MinWidth 55 ·
   * FontSize 12.5 · SemiBold · Foreground #E3F4FF；悬停时 Foreground 变白。
   */
  root: S({
    padding: "3px 9px",
    margin: "0 3px 0 0",
    minWidth: "55px",
    fontSize: "var(--ss-miniaction-font-size)",
    fontWeight: "600",
    color: "var(--ss-miniaction-fg)",
    ":hover": { color: "#ffffff" },
  }),
});

/** BridgeWindow.xaml:345 —— 小蓝钮（minibutton_blue_*）。 */
export function MiniAction(props: ActionProps) {
  const s = useMini();
  const shell = useShell();
  return (
    <ActionButton
      {...props}
      skin={<PlateStack up="minibutton_blue_up.png" over="minibutton_blue_over.png" down="minibutton_blue_down.png" />}
      className={mergeClasses(shell.base, s.root, props.disabled && shell.disabledOpacity, props.className)}
    />
  );
}

const useNode = makeStyles({
  /**
   * BridgeWindow.xaml:49 —— Foreground #CCDFEA，1px 透明边框；
   * hover #508EA6，IsKeyboardFocused #9DE5FF。Border 包 ContentPresenter，不裁剪子元素。
   */
  root: S({
    position: "relative",
    padding: "0",
    border: "1px solid transparent",
    background: "transparent",
    color: "var(--ss-node-fg)",
    ...shorthands.borderRadius("0"),
    minWidth: "0",
    height: "auto",
    ":hover": { ...shorthands.borderColor("var(--ss-node-rim-hover)") },
    ":focus-visible": { ...shorthands.borderColor("var(--ss-node-rim-focus)") },
  }),
});

/**
 * BridgeWindow.xaml:49 —— 星图节点壳；所有「透明边、悬停亮边」的点击区都是它。
 * 皮肤走默认 Button 的描边表（up / disabled；hover / 焦点是上面 :hover / :focus-visible 改的边色，XAML:49），
 * 所以不带 over/down 层，按下由 data-no-down 保持。
 */
export function NodeButton({ children, className, ...props }: ActionProps) {
  const s = useNode();
  const disabled = !!props.disabled;
  return (
    <ActionButton
      {...props}
      skin={<SkinStack up="up" over="up" disabled={disabled} />}
      className={mergeClasses(s.root, disabled && "ss-skin-faded", className)}
    >
      {children}
    </ActionButton>
  );
}

const usePlayerAction = makeStyles({
  /** BridgeWindow.xaml:346 基于 NodeButton：Padding 4,1 · Margin 0 · Cursor Hand */
  root: S({ padding: "1px 4px", margin: "0", cursor: "pointer" }),
});

/** BridgeWindow.xaml:346 —— 玩家资料钮。 */
export function PlayerAction(props: ActionProps) {
  const s = usePlayerAction();
  return <NodeButton {...props} className={mergeClasses(s.root, props.className)} />;
}

/* ───────────── BridgeWindow.xaml:352-362 ItemAction ───────────── */

const useItem = makeStyles({
  root: S({
    /** Padding 7,5 · HorizontalContentAlignment Left · Cursor Hand */
    position: "relative",
    padding: "0",
    ...shorthands.border("0"),
    background: "transparent",
    textAlign: "left",
    justifyContent: "flex-start",
    ...shorthands.borderRadius("0"),
    cursor: "pointer",
    minWidth: "0",
    height: "auto",
  }),
  /** Border Shell：Background #82081626 · Border #395F80 1px · CornerRadius 2；hover #BA0E253A / #7AD7FF */
  shell: S({
    display: "block",
    padding: "5px 7px",
    background: "var(--ss-item-action-bg)",
    border: "1px solid var(--ss-item-action-border)",
    ...shorthands.borderRadius("2px"),
    ":hover": {
      background: "var(--ss-item-action-bg-hover)",
      ...shorthands.borderColor("var(--ss-item-action-border-hover)"),
    },
    ":focus-visible": { ...shorthands.borderColor("var(--ss-item-action-border-focus)") },
  }),
  /** 内层 Border：BorderThickness 0,1,0,0 · #14FFFFFF —— 顶部 1px 高光 */
  gloss: S({ display: "block", ...shorthands.borderTop("1px", "solid", "rgba(255,255,255,0.078)") }),
});

/** BridgeWindow.xaml:352-362 —— 列表行里的物品操作钮。 */
export function ItemAction({ children, className, ...props }: ActionProps) {
  const s = useItem();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, className)}
      data-disabled={props.disabled ? "" : undefined}
    >
      {props.disabled && (
        <span className="ss-skin-layer" data-state="disabled">
          <CommandSkin state="disabled" />
        </span>
      )}
      <span className={s.shell}>
        <span className={s.gloss}>{children}</span>
      </span>
    </Button>
  );
}

/* ───────────── BridgeWindow.xaml:364-379 UnitCardAction ───────────── */

const useUnitCard = makeStyles({
  root: S({
    /** Cursor Hand · FocusVisualStyle null */
    position: "relative",
    padding: "0",
    ...shorthands.border("0"),
    background: "transparent",
    ...shorthands.borderRadius("0"),
    minWidth: "0",
    height: "auto",
    cursor: "pointer",
  }),
  /** Frame：Background #AA06111D · Border #355A7A 1px · CornerRadius 2 */
  frame: S({
    display: "block",
    background: "var(--ss-unit-card-bg)",
    border: "1px solid var(--ss-unit-card-border)",
    ...shorthands.borderRadius("2px"),
    ":hover": {
      background: "var(--ss-unit-card-bg-hover)",
      ...shorthands.borderColor("var(--ss-unit-card-border-hover)"),
    },
    ":active": { background: "var(--ss-unit-card-bg-down)" },
    ":focus-visible": { ...shorthands.borderColor("var(--ss-unit-card-border-focus)") },
  }),
  /** Grid Margin 1.5 + Gloss 顶部 1px #26FFFFFF（hover 时 #60A8ECFF） */
  inner: S({ display: "block", margin: "1.5px", position: "relative" }),
  gloss: S({ position: "absolute", left: "0", right: "0", top: "0", height: "0", ...shorthands.borderTop("1px", "solid", "rgba(255,255,255,0.149)") }),
});

/** BridgeWindow.xaml:364-379 —— 商店 / 军备库的单位卡。 */
export function UnitCardAction({ children, className, ...props }: ActionProps) {
  const s = useUnitCard();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, className)}
      data-disabled={props.disabled ? "" : undefined}
    >
      <span className={s.frame}>
        <span className={s.inner}>
          {children}
          <span className={s.gloss} />
        </span>
      </span>
    </Button>
  );
}