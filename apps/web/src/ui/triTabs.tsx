import { Button, makeStyles, mergeClasses, shorthands } from "@fluentui/react-components";
import type { ActionProps } from "./actions";
import { PlateStack } from "./Skin";

/* BridgeWindow.xaml:347-349 —— 选角页三枚三角页签（左 / 中 / 右） */

const useTri = makeStyles({
  /** Width 74/80/98 · Height 26 · FontSize 13 · SemiBold · Margin 0,0,-8,0 · Foreground #C4DCED */
  root: {
    height: "26px",
    padding: "0",
    border: "none",
    background: "transparent",
    color: "var(--ss-tab-fg)",
    fontSize: "13px",
    fontWeight: "600",
    margin: "0 0 -8px 0",
    boxSizing: "border-box",
    ...shorthands.borderRadius("0"),
    cursor: "pointer",
    ":hover": { color: "#ffffff" },
  },
  selected: { color: "var(--ss-tab-fg-lit)" },
});

function TriButton(props: ActionProps & { width: string; edge: "left" | "middle" | "right"; selected?: boolean }) {
  const s = useTri();
  const { width, edge, selected, ...rest } = props;
  return (
    <Button
      {...rest}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, selected && s.selected, rest.className)}
      // CommanderLobby.cs:167-169 —— 选中：BorderThickness 2 + FontWeight Bold（其余 SemiBold）
      style={{
        width,
        ...(selected ? { border: "2px solid var(--ss-tab-border, #A9CBE3)", fontWeight: 700 } : null),
        ...rest.style,
      }}
    >
      <PlateStack up={`coop-tab-${edge}-${selected ? "selected" : "up"}.png`} over={`coop-tab-${edge}-over.png`} />
      <span className="ss-skin-label">{rest.children}</span>
    </Button>
  );
}

/** BridgeWindow.xaml:347 —— 信息三角页签（74×26，coop-tab-left-*）。 */
export function InfoSkin(props: ActionProps & { selected?: boolean }) {
  return <TriButton edge="left" width="74px" {...props} />;
}

/** BridgeWindow.xaml:348 —— 单位池三角页签（80×26，coop-tab-middle-*）。 */
export function UnitSkin(props: ActionProps & { selected?: boolean }) {
  return <TriButton edge="middle" width="80px" {...props} />;
}

/** BridgeWindow.xaml:349 —— 初始军备三角页签（98×26，coop-tab-right-*）。 */
export function SupplySkin(props: ActionProps & { selected?: boolean }) {
  return <TriButton edge="right" width="98px" {...props} />;
}
