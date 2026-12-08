/**
 * 指挥官页控件层出口。六个指挥官页（设施族 / 帝国财政 / 帝国政策 / 原始进化腔）
 * 只从这里取控件，屏里不手写样式；样式与令牌在 styles/commander.css。
 */
import "../../styles/commander.css";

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
  Button,
  Card,
  CommanderBanner,
  CommanderPortrait,
  CommanderScope,
  CommanderScreen,
  EmptyState,
  Grid,
  ItemIcon,
  Meter,
  Reveal,
  SectionHeader,
  Stack,
  Stat,
  Tabs,
  Tip,
  TwoPane,
  Wallet,
  type ButtonProps,
  type CardProps,
  type TabItem,
} from "./kit";

export { OfferCard, OfferGrid, TraitAllocator, shelfState, type OfferRow } from "./offers";

export { ArtBackdrop, Chip, CommanderArt, Divider, Hero, Plate } from "./decor";
