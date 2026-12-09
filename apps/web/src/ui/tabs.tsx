import { Button, makeStyles, mergeClasses, shorthands } from "@fluentui/react-components";
import type { ActionProps } from "./actions";
import { SkinStack } from "./Skin";

/* ───────────── 设置页页签：BridgeWindow.xaml:42-43 + SettingsStyles.xaml ───────────── */
/* 定位交给 .ss-skin（position:relative + 皮肤层 absolute:inset:0）；这里只写 XAML 的 Padding / MinHeight。 */
/* minWidth:0 必须走内联样式：Fluent 的 .fui-Button（min-width:96px）是在运行时注入的，和 makeStyles 出来的类
   同特异性、却更晚，所以写在 makeStyles / 静态 CSS 里的 min-width:0 都压不住它（实测页签被撑成 96）。
   内联样式不参与特异性比较，WPF 的「宽 = 内容 + Padding」才落得下来。 */

const useSettingsTab = makeStyles({
  root: {
    /** BridgeWindow.xaml:42 —— Foreground #C9E2F3 · MinHeight 30 · Cursor Hand · 内容 Margin 14,0 */
    minHeight: "30px",
    /** 行是 minHeight：按钮自撑满，标签才不会缩成一行字。 */
    alignSelf: "stretch",
    /** 内容 Margin 14,0 落在标签上（XAML 的 ContentPresenter Margin） */
    padding: "0 14px",
    justifyContent: "flex-start",
    border: "none",
    background: "transparent",
    color: "var(--ss-settings-fg)",
    ...shorthands.borderRadius("0"),
  },
});

/** BridgeWindow.xaml:42 —— 设置页行（row-normal / row-hover / row-selected）。 */
export function SettingsTab({ active, ...props }: ActionProps & { active?: boolean }) {
  const s = useSettingsTab();
  // Fluent Button 不认 conformity：收下、不往下传（皮肤本来就不带圆角）
  const { conformity, ...rest } = props;
  void conformity;
  return (
    <Button
      {...rest}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, props.className)}
      style={{ alignSelf: "stretch", justifyContent: "flex-start", minWidth: 0, ...props.style }}
    >
      <SkinStack up={active ? "row-selected" : "row-normal"} over="row-hover" />
      <span className="ss-skin-label">{props.children}</span>
    </Button>
  );
}

const useSettingsSelected = makeStyles({
  root: {
    /** BridgeWindow.xaml:43 —— Foreground #F1FAFF，固定 row-selected（内容 Margin 14,0 同 :42） */
    minHeight: "30px",
    alignSelf: "stretch",
    padding: "0 14px",
    justifyContent: "flex-start",
    border: "none",
    background: "transparent",
    color: "var(--ss-settings-fg-selected)",
    ...shorthands.borderRadius("0"),
  },
});

/** BridgeWindow.xaml:43 —— 选中态页签。 */
export function SettingsTabSelected(props: ActionProps) {
  const s = useSettingsSelected();
  const { conformity, ...rest } = props;
  void conformity;
  return (
    <Button
      {...rest}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, props.className)}
      style={{ alignSelf: "stretch", minWidth: 0, ...props.style }}
    >
      <SkinStack up="row-selected" />
      <span className="ss-skin-label">{props.children}</span>
    </Button>
  );
}

/* ───────────── BridgeWindow.xaml:18-30 SectorTab ───────────── */

const useSector = makeStyles({
  root: {
    height: "30px", // RouteHud.cs:78 tab.Height=30
    /* 一排页签按 30px 高撑开：不跟着行里最高的那个长高 */
    alignSelf: "flex-start",
    width: "fit-content",
    minWidth: "112px", // RouteHud.cs:78 tab.MinWidth=112
    padding: "0 14px", // RouteHud.cs:78
    margin: "0 2px", // RouteHud.cs:78
    border: "none",
    borderBottom: "1px solid var(--ss-sector-border)",
    /* 底色由皮肤层给（SkinStack 的 sector-bg*）；外壳透明，否则悬停时 up 层的底色会盖掉 over 层
       这里若留着 background，SkinStack 就没意义 —— 与 XAML 的 Border 底色是同一件事 */
    background: "transparent",
    color: "var(--ss-sector-fg)",
    fontSize: "var(--ss-type-body)",
    cursor: "pointer",
    ...shorthands.borderRadius("0"),

    ":focus-visible": { boxShadow: "inset 0 0 0 1px var(--ss-tile-rim-selected)" },
  },
  selected: {
    color: "var(--ss-sector-fg-selected)",
    fontWeight: "600",
  },
  disabled: { color: "var(--ss-sector-fg-disabled)" },
  /** BridgeWindow.xaml:23 —— Rail：72×2 #77DCF2，贴底 */
  rail: { position: "absolute", zIndex: 1, left: "50%", bottom: "0", width: "72px", height: "2px", background: "var(--ss-sector-rail)", transform: "translateX(-50%)" },
});

/**
 * BridgeWindow.xaml:18-30 —— 星图上方的扇区页签。
 * 底色是 Border 的纯色：up 层 = 常态 / 选中底色（XAML 的 Tag=True），over 层 = 悬停 / 焦点底色（触发器只改 Plate）。
 */
export function SectorTab({ selected, ...props }: ActionProps & { selected?: boolean }) {
  const s = useSector();
  return (
    <Button
      {...props}
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root, selected && s.selected, props.disabled && s.disabled, props.className)}
    >
      <SkinStack up={selected ? "sector-bg-selected" : "sector-bg"} over="sector-bg-hover" />
      <span className="ss-skin-label">{props.children}</span>
      {selected && <span className={s.rail} />}
    </Button>
  );
}

/* ───────────── BridgeWindow.xaml:31-41 RouteDestination ───────────── */

const useRouteDestination = makeStyles({
  root: {
    /** FontSize 14 · Normal · 文字底下 Border Margin 8,6 Background #AE071820 CornerRadius 2 */
    minWidth: "76px",
    height: "34px",

    border: "none",
    background: "transparent",
    color: "var(--ss-window-fg)",
    fontSize: "var(--ss-type-body)",
    cursor: "pointer",
    ...shorthands.borderRadius("0"),
  },
  /** xaml:37 的 Border Margin 8,6 —— ContentPresenter 的 Margin 落在标签层上（壳不再给它内缩，外框就是 76×34） */
  label: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    margin: "6px 8px",
    background: "var(--ss-route-label-bg)",
    ...shorthands.borderRadius("2px"),
    whiteSpace: "nowrap",
  },
});

/**
 * BridgeWindow.xaml:31-41 —— RaceDock 上的导航键。
 * 贴图状态由调用方给（RouteHud.cs:20 `"nav-"+dockRace+(selected?"-lit":"-idle")`，
 * 悬停色 DockHover 同样是 -lit）。
 */
export function RouteDestination({
  skin,
  hoverSkin,
  ...props
}: ActionProps & { skin: string; hoverSkin?: string }) {
  const s = useRouteDestination();
  return (
    <Button {...props} appearance="transparent" className={mergeClasses("ss-skin", s.root, props.className)}>
      <SkinStack up={skin} over={hoverSkin ?? skin} />
      <span className={mergeClasses("ss-skin-label", s.label)}>{props.children}</span>
    </Button>
  );
}
