/**
 * 控件库出口。业务代码只从这里 import，不要直接拿 Fluent 原语当按钮
 * （PORT-CONTRACT §4：一个源码控件 = 一个导出组件）。
 */
export { motion } from "./anim";
export { AssetImage, AssetImageButton } from "./AssetImage";
export { routeIcon, ScreenFocus } from "./assets";
export { px, S } from "./px";
export { pub } from "./paths";
export { CommandSkin, type CommandSkinState } from "./Skin";
export { SkinBox } from "./SkinBox";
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
export { HomeCommand, MenuLink } from "./links";
export { LobbyListItem, OfficerTile } from "./lobby";
export { OverlayFrame, OverlayHost, overlay, OverlayButton, type OverlayEntry, type OverlayHandle } from "./overlay";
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
export { InfoSkin, SupplySkin, UnitSkin } from "./triTabs";