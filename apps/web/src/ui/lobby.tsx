import { Button, makeStyles, mergeClasses, shorthands } from "@fluentui/react-components";
import type { ActionProps } from "./actions";
import { SkinStack } from "./Skin";

/* BridgeWindow.xaml:350 LobbyListItem —— 存档浏览的列表行（选角页已改用 HUD 控件） */

const useLobby = makeStyles({
  root: {
    /** Margin 2 · FontSize 14 · Foreground #CCE2F2 · 行高 38 · 内容 Margin 12,0 */
    position: "relative",
    display: "block",
    width: "calc(100% - 4px)",
    height: "38px",
    margin: "2px",
    padding: "0 12px",
    border: "none",
    background: "transparent",
    color: "var(--ss-lobby-fg)",
    fontSize: "var(--ss-type-body)",
    justifyContent: "flex-start",
    cursor: "pointer",
    ...shorthands.borderRadius("0"),
  },
  /** IsSelected：Foreground 白 · SemiBold */
  selected: { color: "#ffffff", fontWeight: "600" },
  /** IsEnabled=false：Opacity .45 */
  disabled: { opacity: "var(--ss-lobby-opacity-disabled)" },
  /** Template 内容 Margin 12,0 —— 标签就是 .ss-skin-label，这里只补左右（壳无 padding） */
  label: { margin: "0 12px", textAlign: "left" },
});

/** BridgeWindow.xaml:350 —— 列表条目（row-normal / row-hover / row-selected）。 */
export function LobbyListItem({ selected, ...props }: ActionProps & { selected?: boolean }) {
  const s = useLobby();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, selected && s.selected, props.disabled && s.disabled, props.className)}
    >
      <SkinStack up={selected ? "row-selected" : "row-normal"} over="row-hover" />
      <span className="ss-skin-label">{props.children}</span>
    </Button>
  );
}
