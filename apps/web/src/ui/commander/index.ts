/**
 * 指挥官页控件层出口。六个指挥官页（设施族 / 帝国财政 / 帝国政策 / 原始进化腔）
 * 只从这里取控件，屏里不手写样式；样式与令牌在 styles/commander.css。
 */
import "../../styles/commander.css";
import "../../styles/commander-skins.css";
// 斯托科夫的精工生化控件层：只在 [data-commander="stukov"][data-race="terran"] 下生效，
// 必须排在 commander.css / commander-skins.css 之后（泰伦规则先铺底，这里覆盖）。
import "../../styles/stukov-controls.css";

export {
  BUST,
  commanderLook,
  hexToRgb,
  itemArt,
  rankColor,
  rankName,
  signed,
  type CommanderId,
  type CommanderLook,
} from "./theme";

export {
  BattleOverlay,
  Button,
  Card,
  CommanderBanner,
  CommanderPortrait,
  CommanderScope,
  CommanderScreen,
  EmptyState,
  Grid,
  HoverTip,
  ItemIcon,
  Meter,
  Reveal,
  SectionHeader,
  Stack,
  Stat,
  Stepper,
  Tabs,
  Tip,
  TwoPane,
  Wallet,
  type ButtonProps,
  type CardProps,
  type StepperProps,
  type TabItem,
} from "./kit";

export { OfferCard, OfferGrid, TraitAllocator, shelfState, type OfferRow } from "./offers";
export { OfferItem, priceTag, rankRow, type DataRows, type OfferItemProps } from "./offerItem";

export { ArtBackdrop, Chip, CommanderArt, Divider, Hero, Plate } from "./decor";
