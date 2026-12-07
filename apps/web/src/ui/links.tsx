import { Button, makeStyles, mergeClasses } from "@fluentui/react-components";
import type { ActionProps } from "./actions";

/** 状态层：hover / 焦点 / 按下由 .ss-skin 的伪类决定（styles/base.css），不再需要 render-prop。 */

/* MenuStyles.xaml:2-7 MenuLink */

const useMenuLink = makeStyles({
  root: {
    /** Foreground #A9C8DE · FontSize 15 · Padding 10,7 · Cursor Hand */
    position: "relative",
    padding: "7px 10px",
    border: "none",
    background: "transparent",
    color: "var(--ss-link-fg)",
    fontSize: "var(--ss-link-font-size)",
    borderRadius: "0",
    cursor: "pointer",
    minWidth: "0",
    height: "auto",
    /** hover #E7F9FF / focus #FFFFFF / pressed #5EC8F4 */
    ":hover": { color: "var(--ss-link-fg-hover)" },
    ":focus-visible": { color: "var(--ss-link-fg-focus)" },
    ":active": { color: "var(--ss-link-fg-pressed)" },
  },
  /** 底部 1px #79DBFF：悬停 Opacity .8、键盘焦点 1 */
  focus: {
    position: "absolute",
    left: "0",
    right: "0",
    bottom: "0",
    borderBottom: "1px solid var(--ss-link-focus-bar)",
    opacity: 0,
  },
  focusHover: { opacity: 0.8 },
  focusOn: { opacity: 1 },
});

/** MenuStyles.xaml:2-7 —— 主菜单里的文字链接。 */
export function MenuLink(props: ActionProps) {
  const s = useMenuLink();
  return (
    <Button {...props} appearance="transparent" className={mergeClasses("ss-skin", s.root, props.className)}>
      <span className="ss-skin-label">{props.children}</span>
      <span className={mergeClasses(s.focus, s.focusHover)} data-link-focus />
    </Button>
  );
}

const useHome = makeStyles({
  root: {
    /** MenuStyles.xaml:8-25 —— Foreground = DynamicResource FactionAccent（由 screen 用 style 覆盖） */
    position: "relative",
    display: "block",
    width: "100%",
    padding: "0",
    border: "none",
    background: "transparent",
    color: "var(--ss-home-command-fg)",
    fontSize: "inherit",
    borderRadius: "0",
    cursor: "pointer",
    minWidth: "0",
    height: "auto",
    // MenuStyles.xaml:16 —— ContentPresenter HorizontalAlignment=Left；.ss-skin 是 inline-flex，默认居中，这里拉回左（QuitLink 上被 style 覆盖成 center）
    justifyContent: "flex-start",
    ":hover": { color: "var(--ss-home-command-fg-hover)" },
    ":focus-visible": { color: "var(--ss-home-command-fg-focus)" },
    ":disabled": { opacity: 0.48 },
    /** 悬停时 Marker .23→.90、Rule .28→.80（MenuStyles.xaml:19） */
    ":hover .ss-home-marker": { opacity: 0.9 },
    ":hover .ss-home-rule": { opacity: 0.8 },
    /** 键盘焦点两者都到 1（MenuStyles.xaml:20） */
    ":focus-visible .ss-home-marker, :focus-visible .ss-home-rule": { opacity: 1 },
    /** 按下时 Label 下移 1px（MenuStyles.xaml:21） */
    ":active .ss-home-label": { transform: "translateY(1px)" },
  },
  /** Marker 5×5 #36BCEB @ Margin 3,0,0,0 */
  marker: { position: "absolute", left: "3px", top: "50%", width: "5px", height: "5px", background: "var(--ss-home-command-marker)", transform: "translateY(-50%)", opacity: 0.23 },
  /** Rule 1px #49A6C4 @ Margin 19,0,8,3 */
  rule: { position: "absolute", left: "19px", right: "8px", bottom: "3px", height: "1px", background: "var(--ss-home-command-rule)", opacity: 0.28 },
  /** Label Margin 30,0,8,0 */
  label: { display: "block", margin: "0 8px 0 30px", textAlign: "left" },
});

/** MenuStyles.xaml:8-25 —— 主菜单的一行命令（开始冒险 / 读取旅程 / …）。 */
export function HomeCommand(props: ActionProps) {
  const s = useHome();
  return (
    <Button {...props} appearance="transparent" className={mergeClasses("ss-skin", s.root, props.className)}>
      <span className={mergeClasses(s.marker, "ss-home-marker")} />
      <span className={mergeClasses(s.rule, "ss-home-rule")} />
      <span className={mergeClasses(s.label, "ss-home-label")}>{props.children}</span>
    </Button>
  );
}
