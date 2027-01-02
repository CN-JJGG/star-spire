/**
 * 控件库出口。业务代码只从这里 import，按钮一律取这里的导出，不直接用 Fluent 原语
 * （PORT-CONTRACT §4：一个源码控件 = 一个导出组件）。
 */
export { motion, usePresence } from "./anim";
export { curtain, CurtainHost } from "./curtain";
export { LoadingProgress } from "./loading";
export { AssetImage, AssetImageButton } from "./AssetImage";
export { routeIcon, ScreenFocus } from "./assets";
export { px, S } from "./px";
export { pub } from "./paths";
export { CommandSkin, type CommandSkinState } from "./Skin";
export {
  BlueAction,
  GoldAction,
  ItemAction,
  MiniAction,
  NodeButton,
  PlayerAction,
  UnitCardAction,
  type ActionProps,
} from "./actions";
export { DefaultAction, FactionButton, ProgressBar } from "./faction";
export { PlateStack, SkinStack } from "./Skin";
export { DockBar, DockButton, type DockBarProps, type DockButtonProps } from "./dock";
export { ChartSectorTabs, ChartZoomBar, StarNode, type StarNodeProps } from "./chart";
export { HomeCommand, MenuLink } from "./links";
export { NpcAction, NpcChoice, NpcDialog, type NpcChoiceProps, type NpcDialogProps } from "./npcDialog";
export {
  HudButton,
  HudDataList,
  HudDossier,
  HudField,
  HudFrame,
  HudInput,
  HudMenu,
  HudNotice,
  HudPanel,
  HudPortrait,
  HudProvider,
  HudSelect,
  HudSlider,
  HudSwitch,
  HudTabBar,
  HudTabs,
  HudTile,
  HudTooltip,
  type HudButtonProps,
  type HudDataRow,
  type HudDossierProps,
  type HudInputProps,
  type HudMenuItem,
  type HudOption,
  type HudPortraitProps,
  type HudTabItem,
  type HudTileProps,
  type HudTone,
} from "./hud";
export {
  AcquiredItemCard,
  AcquisitionModal,
  type AcquiredItem,
  type AcquiredItemCardProps,
  type AcquiredItemKind,
  type AcquisitionModalProps,
} from "./acquisition";
export { LobbyListItem } from "./lobby";
export { OverlayHost, overlay, type OverlayEntry, type OverlayHandle } from "./overlay";
export {
  Caption,
  CatalogPan,
  GameTooltip,
  PanelFrame,
  ShelfScroll,
  Slider,
  Strip,
  Textarea,
  Tile,
} from "./primitives";
export { RouteDestination, SectorTab, SettingsTab, SettingsTabSelected } from "./tabs";
/* 指挥官页（设施族 / 帝国财政 / 帝国政策 / 原始进化腔）的共用控件层；屏里从 ui/commander 直接取。 */
export { inWebViewShell, openExternal } from "./external";
export * from "./commander";

export { AssemblyRoster, AssemblyEditor } from "./assembly";

export { Training } from "./commander/Training";
export { ContactPortrait } from "./ContactPortrait";
export { LeviathanConsole } from "./commander/leviathan";
/* 报错界面底部的「尖塔反馈表」链接（showNotice / ErrorBoundary / 各屏内联错误共用）。 */
export { FEEDBACK_LABEL, FEEDBACK_URL, FeedbackLink } from "./FeedbackLink";
