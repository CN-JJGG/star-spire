import type { Json } from "./frames";

/**
 * 动作类型 —— 字段一律照 基线源代码/Archipelago/session.py 的 `command.get(...)` 分支；
 * 只列实现里出现的字段：后端按 action 分支读键，多余字段不参与解析（PORT-CONTRACT §3）。
 */

export interface Close {
  action: "close";
}

export interface Refresh {
  action: "refresh";
}

/** session.py:413-415 */
export interface SetFreeSelect {
  action: "set_free_select";
  enabled: boolean;
}

/** session.py:440-451 —— save_prompt 不带 name；save_slot 带 name（空串由后端回落到当前名）。 */
export interface SavePrompt {
  action: "save_prompt";
}
export interface SaveSlot {
  action: "save_slot";
  name?: string;
}

/** session.py:453-455 */
export interface Console {
  action: "console";
  text: string;
}

/** session.py:457-462 */
export interface Sector {
  action: "sector";
  sector: number;
}

/** session.py:463-466 */
export interface EventDetail {
  action: "event_detail";
  key: string;
  /**
   * 请求来源：悬停取说明（story 屏的事件遗物提示）。
   * 会话把 `source` 原样回给帧，主循环据此跳过「scene 外才开浮窗」那一段（index.tsx）。
   */
  source?: "hover";
}

/** session.py:467-469 */
export interface Effects {
  action: "effects";
}

/** session.py:470-476 —— collect 带 option（stored 不带）。 */
export interface Stored {
  action: "stored";
}
export interface Collect {
  action: "collect";
  option?: string;
}

/** session.py:477-483 —— 带 option 领取一档；不带 option 只是把仍待领取的队列重新打开。 */
export interface Reward {
  action: "reward";
  option?: string;
}

/** session.py:487-513 */
export interface PrimalClose {
  action: "primal_close";
  visit: string;
}
export interface PrimalOpen {
  action: "primal_open";
  visit: string;
}
/** primal_edit 的其余字段由 primal_chamber.PrimalChamber.change(command) 读，屏幕照它填。 */
export interface PrimalEdit {
  action: "primal_edit";
  visit: string;
  [key: string]: unknown;
}

/** session.py:514-530 —— mengsk_fiscal / mengsk_policy 不带参数。 */
export interface MengskFiscal {
  action: "mengsk_fiscal";
}
export interface MengskPolicy {
  action: "mengsk_policy";
}
/** session.py:519-524 —— key + level(默认 5) */
export interface MengskSlider {
  action: "mengsk_slider";
  key: string;
  level: number;
}
/** session.py:526-531 —— slot + policy；卸下政策时 policy 必须发 null（不是空串）。 */
export interface MengskSlot {
  action: "mengsk_slot";
  slot: number;
  policy: string | null;
}

/** session.py:541-551 —— facility 不带参数；facility_buy 带 token；allocate 带 key + step。 */
export interface Facility {
  action: "facility";
}
export interface FacilityBuy {
  action: "facility_buy";
  token: string;
}
export interface Allocate {
  action: "allocate";
  key: string;
  step: number;
}

/** session.py:552-569 */
export interface BountyAccept {
  action: "bounty_accept";
  id: string;
}
export interface BountyCancel {
  action: "bounty_cancel";
  id: string;
}
export interface BountyRefresh {
  action: "bounty_refresh";
}

/** session.py:571-580 */
export interface DeveloperShop {
  action: "developer_shop";
  request: Json;
  query?: string;
  group?: string;
  page?: number;
}
export interface DeveloperBuy {
  action: "developer_buy";
  token: string;
}

/** session.py:582-589 —— shop 不带参数；其余三个都带 token。 */
export interface Shop {
  action: "shop";
}
export interface ShopBuy {
  action: "buy";
  token: string;
}
export interface LockTech {
  action: "lock_tech";
  token: string;
}
export interface RerollShop {
  action: "reroll_shop";
  token: string;
}
export interface ShopService {
  action: "shop_service";
  token: string;
}

/** session.py:590-594 */
export interface Inventory {
  action: "inventory";
}
export interface UseMaterial {
  action: "use_material";
  token: string;
}
export interface DiscardMaterial {
  action: "discard_material";
  token: string;
}

/** SC2 -displayMode 语义：窗口化 / 无边框全屏 / 独占全屏。 */
export type GameDisplayMode = "windowed" | "borderless" | "fullscreen";

/** session.py:596-603 —— displayMode 来自 slay_display.json。 */
export interface DeveloperPlay {
  action: "developer_play";
  mission: number;
  displayMode: GameDisplayMode;
}
/** session.py:605-610 —— option 是事件 id；mission 同理。 */
export interface StartDeveloperEvent {
  action: "start_developer_event";
  option: string;
  mission?: number;
}

/** session.py:647-650 */
export interface SkipBattle {
  action: "skip_battle";
  mission: number;
  floorToken?: string;
}

/**
 * session.py 的 skip_failed_battle —— 战斗没打赢（失败或意外退出）后直接写掉本关，不必重开本关。
 * reward=true 按完美胜利结算（临阵退缩），false 只推进路线、不发本关奖励（溜了溜了）。
 */
export interface SkipFailedBattle {
  action: "skip_failed_battle";
  mission: number;
  /** 无尽模式的楼层 token，非无尽为 -1（照 briefing 帧的 floorToken 发 number）。 */
  floorToken?: number;
  reward: boolean;
}

/** session.py:659-660 —— 星图上点节点。 */
export interface Select {
  action: "select";
  mission: number;
}

/** session.py:661-687 —— launch：战斗带 displayMode；其余房间（gift / merchant / chest / event）只带 mission。 */
export interface Launch {
  action: "launch";
  mission: number;
  displayMode?: GameDisplayMode;
}

/** session.py:604 / 622 / 702 / 740-780 —— 房间内确认选项。 */
export interface Choose {
  action: "choose";
  mission: number;
  option: string;
}

export type Action =
  | Close | Refresh | SetFreeSelect | SavePrompt | SaveSlot | Console | Sector | EventDetail
  | Effects | Stored | Collect | Reward | PrimalClose | PrimalOpen | PrimalEdit
  | MengskFiscal | MengskPolicy | MengskSlider | MengskSlot
  | { action: "abathur_save"; slot: string; plan: import("../ui/assembly").Plan | null; receipt: string }
  | Facility | FacilityBuy | Allocate | BountyAccept | BountyCancel | BountyRefresh
  | DeveloperShop | DeveloperBuy | Shop | ShopBuy | LockTech | RerollShop | ShopService
  | Inventory | UseMaterial | DiscardMaterial | DeveloperPlay | StartDeveloperEvent
  | SkipBattle | SkipFailedBattle | Select | Launch | Choose
  | { action: "cancel_launch"; token: string };

export type ActionName = Action["action"];

/** PORT-CONTRACT §3 列的 35 个动作名；漏一个就是协议缺口，用测试守住。 */
export const ACTION_NAMES = [
  "close", "refresh", "select", "preview", "sector", "stored", "choose", "collect",
  "launch", "cancel_launch", "skip_battle", "skip_failed_battle", "save_prompt", "save_slot", "shop", "inventory",
  "use_material", "discard_material", "facility", "facility_buy", "allocate",
  "bounty_accept", "bounty_refresh", "bounty_cancel", "primal_open", "primal_close",
  "mengsk_fiscal", "mengsk_policy", "mengsk_slider", "mengsk_slot",
  "developer_shop", "developer_buy", "developer_play", "start_developer_event",
  "event_detail", "console", "set_free_select", "reward",
] as const;

/**
 * 契约表里有、但 session.py 没有同名分支的动作：`preview`。
 * 它的效果在实现里由 `select` 到达（session.py:659-687 按 kind 分派）。屏幕直接发 select。
 */
export const PREVIEW_ALIAS = "select" as const;
