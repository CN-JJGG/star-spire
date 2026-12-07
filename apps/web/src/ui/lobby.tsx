import { Button, makeStyles, mergeClasses, shorthands } from "@fluentui/react-components";
import { ActionButton, type ActionProps } from "./actions";
import { AssetImage } from "./AssetImage";
import { pub } from "./paths";
import { SkinStack } from "./Skin";

/* BridgeWindow.xaml:350 LobbyListItem —— 选角页的指挥官列表行 */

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
    fontSize: "14px",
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

/** BridgeWindow.xaml:350 —— 指挥官列表条目（row-normal / row-hover / row-selected）。 */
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

/* BridgeWindow.xaml:351 OfficerTile —— 选角页顶部的头像格 */

const useOfficer = makeStyles({
  root: {
    /** Margin 0,0,4,0 · 53×67 外框 · 41×52 内画（圆角 2.5/3） */
    position: "relative",
    width: "53px",
    height: "67px",
    padding: "0",
    margin: "0 4px 0 0",
    border: "none",
    background: "transparent",
    cursor: "pointer",
    ...shorthands.borderRadius("0"),
    minWidth: "0",
    flexShrink: 0,
  },
  portrait: {
    position: "absolute",
    left: "6px",
    top: "7.5px",
    width: "41px",
    height: "52px",
    ...shorthands.borderRadius("3px", "2.5px"),
    overflow: "hidden",
  },
  previewPortrait: { opacity: 0.72 },
  /** selecttile_basic_* 三态贴图铺满 53×67 */
  frame: { position: "absolute", inset: "0", width: "100%", height: "100%" },
  /** PreviewLock：右下角 #E60C1722 · 圆角 2 · Padding 3，里面是锁形图标（Segoe MDL2 E72E） */
  lock: {
    position: "absolute",
    right: "6px",
    bottom: "7px",
    background: "rgba(12, 23, 34, 0.9)",
    ...shorthands.borderRadius("2px"),
    padding: "3px",
    fontSize: "11px",
    color: "#f1deac",
    lineHeight: "1",
  },
});

/**
 * BridgeWindow.xaml:351 —— 指挥官头像格。
 * @param icon    public/ 下的相对路径（Landing.cs:18 `slay_assets/commanders/<id>_icon.png`）。
 * @param preview True 时肖像降到 .72 并显示锁标（Dehaka / Stukov 仅供预览，Landing.cs:11）。
 *
 * 三态：正常 / 悬停 / 选中。正常与选中直接换贴图；悬停那张叠上来，由 base.css 的
 * .ss-officer-hover 规则在 :hover / :focus-visible 时露出（BridgeWindow.xaml:351 的三个触发器）。
 */
export function OfficerTile({
  icon,
  label,
  selected,
  preview,
  ...props
}: Omit<ActionProps, "icon"> & { icon: string; label: string; selected?: boolean; preview?: boolean }) {
  const s = useOfficer();
  return (
    <ActionButton
      {...props}
      title={label}
      aria-label={label}
      skin={null}
      className={mergeClasses("ss-skin", s.root, props.className)}
    >
      <span className={mergeClasses(s.portrait, preview && s.previewPortrait)}>
        <AssetImage path={icon} alt={label} fit="cover" style={{ width: "100%", height: "100%" }} />
      </span>
      <img
        aria-hidden
        alt=""
        className={s.frame}
        src={pub(`theme/Blizzard/ui_battlenet_glue_coop_selecttile_basic_${selected ? "selected" : "normal"}.png`)}
      />
      <img aria-hidden alt="" className={mergeClasses(s.frame, "ss-officer-hover")} src={pub("theme/Blizzard/ui_battlenet_glue_coop_selecttile_basic_hover.png")} />
      {/* 预览锁：基线 PreviewLock 是图形不是字形（CommanderLobby 的 OfficerTile 模板），
          JSX 里写 "\uE72E" 只会印出字面量，所以用内联 SVG 画一把锁 */}
      <span className={s.lock} style={{ visibility: preview ? "visible" : "hidden" }} aria-hidden>
        <svg viewBox="0 0 12 14" width="12" height="14" fill="none">
          <rect x="1" y="6" width="10" height="7" rx="1.5" fill="#0B1622" stroke="#8FB6CE" strokeWidth="1" />
          <path d="M3.5 6V4.2a2.5 2.5 0 0 1 5 0V6" stroke="#8FB6CE" strokeWidth="1" strokeLinecap="round" />
        </svg>
      </span>
    </ActionButton>
  );
}
