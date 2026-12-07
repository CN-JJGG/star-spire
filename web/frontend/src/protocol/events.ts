/**
 * 后端 → 前端的消息契约。
 *
 * 名字必须与 session.py 的 emit("…") 完全一致 —— web/scripts/check-protocol.py 会校验。
 * 载荷形状由 fixtures/*.json 给出（当前由 emit 参数推导，尚未用真机存档校准）。
 */

export const EVENTS = [
  "ready", "route", "briefing", "shop", "inventory", "facility", "primal", "primal_error",
  "choices", "event_detail", "effects", "developer_shop", "notice", "console",
  "mengsk_fiscal", "mengsk_policy",
  "save_prompt", "launch", "error",
] as const;

export type EventName = (typeof EVENTS)[number];

export interface Envelope<K extends EventName = EventName> {
  event: K;
  [key: string]: unknown;
}

/** 快照类事件：每次都是全量，前端只重建、不做增量。 */
export const SNAPSHOT_EVENTS = ["route", "shop", "inventory", "facility"] as const;
export type SnapshotEvent = (typeof SNAPSHOT_EVENTS)[number];

export interface RouteNode {
  id: number;
  layer: number;
  lane: number;
  x: number | null;
  next: number[];
  name: string;
  world: string;
  preview: boolean;
  kind: "battle" | "gift" | "event" | "mystery" | "chest" | "merchant" | string;
  boss: boolean;
  risk: boolean;
  free: boolean;
  frontier: boolean;
  /**
   * 战争迷雾原值 = Kivy 的 slay_expedition.hidden(rules, ctx, mid)（slay_expedition.py:991-1001：
   * boss 不遮、没开雾或有揭示遗物不遮、超过当前前沿两层才遮）。Kivy 的 mission_callback 在
   * can_launch 之后先拦它、只弹 route_notice（slay_command_ui.py:1641-1642）；自由选关的
   * can_launch 旁路（slay_the_starcraft.py:3812-3816）与先知视野只影响显示，不放开这道门。
   */
  hidden?: boolean;
  /**
   * 该层可选列数：节点上的 lane_count（缺省 3，最少 2）。
   * Kivy slay_command_ui.resolve_endless_positions 按它把节点摆进三列。
   */
  lane_count?: number;
  /**
   * slay_command_ui.STATUS 的五档。selected（当前任务）与 abandoned（不可达，画叉）
   * 由 rules.node_status 判定（endless 看 endless.selected，其余看 chosen_path 的可达集）；
   * open/done/locked 仍由 route_view.chart_snapshot 的原有算法给出。
   */
  state: "open" | "done" | "locked" | "selected" | "abandoned";
  /**
   * 事件记录正文：route_view.chart_snapshot 用 slay_events.record_text 渲染（slay_events.py:403）。
   * 只有已选的事件房带它；迷雾遮住的节点不带（slay_expedition.py:1102-1105 挂记录，Kivy :868-871 取正文）。
   */
  event_record?: string;
  /**
   * 战斗节点的未收集地点：Kivy 的 mission_tooltip_section 用
   * manager.sort_unfinished_locations(mid)[0]（slay_command_ui.py:1542）列出
   * 「地点 -> item_reward_markup(exact_item_for_location)」（worlds/sc2/slay_the_starcraft.py:11577-11591）。
   * item 是 Kivy 的奖励颜色 markup（:11371-11449），前端用 Rich 渲染。
   * 迷雾遮住的节点不带（:1541 的 hidden 判定）；房间节点不带。
   */
  remaining?: { name: string; item: string }[];
  /**
   * 战斗 tooltip 的其余段，逐段对应 Kivy 的 mission_tooltip_section
   * （worlds/sc2/slay_the_starcraft.py:11497-11593）；任务名仍用 name。
   * 后端 route_view.battle_tooltip / mission_effects 按同一套函数算出，不在前端重算：
   * status   = node_status 原值（loading/available/selected/future/completed/abandoned，
   *            即 :11533 的 status_names 键）；
   * reward   = credit_reward（:11537）；
   * kerrigan = 节点 kerrigan 且 _progression_owned(ctx, KERRIGAN_UNLOCK)（:11541）；
   * lotv     = 节点的 lotv，即 Spear of Adun（:11545）；
   * mutators/blessings = [{name, desc, color}]，突变已按 _mutation_allowed_for_mission 过滤
   *            （:11551-11563），color 是 :11477-11487 / :11569 两张严重度表的 RGB 十六进制，
   *            突变不到 4 级时是 null，祝福总有颜色。
   * 迷雾遮住的节点与房间节点不带。
   */
  status?: string;
  reward?: number;
  kerrigan?: boolean;
  lotv?: boolean;
  mutators?: { name: string; desc: string; color: string | null }[];
  blessings?: { name: string; desc: string; color: string | null }[];
}

export interface GearSlot {
  name: string;
  icon: string | null;
  detail: string;
  counter: number | null;
}

export interface RouteFrame {
  commander: string;
  running: boolean;
  /**
   * 启动窗口还在不在：Kivy 的 manager.launching（worlds/sc2/client_gui.py:153 声明、:1695
   * play_mission 成功后置位；任务结束或本关 bot 连上（setup_done）后由 finish_launching 看门狗清掉，
   * slay_command_ui.py:1479-1488，slay_launch.py:380 的 finally 再兜底）。后端是 session.py 的
   * launching()：任务还活着且本关 bot 尚未 setup_done。启动遮罩靠它收起（screens/home/LaunchOverlay.tsx）；
   * 旧帧没有此键。
   */
  launching?: boolean;
  /**
   * 启动阶段行 = ctx.slay_launch_stage（slay_command_ui.py:1515 的 view.text），由
   * slay_launch.py:232-238 的 stage() 写入，只有三条文案：准备地图和模组 / 准备快捷键配置 /
   * 启动星际2并连接本地接口。旧帧没有此键 → 那一行不显示（screens/home/LaunchOverlay.tsx 读它）。
   */
  launchStage?: string;
  credits: number;
  creditFloor: number;
  mengskPending: number;
  missions: { id: number; kind: string; name: string }[];
  chart: RouteNode[];
  developerEvents: unknown[];
  developerBattles: unknown[];
  freeSelect: boolean;
  race: string;
  mode: string;
  /**
   * Kivy 的 adventure_mode = slay_expedition.enabled（game_mode == MODE，MODE='expedition'；
   * slay_expedition.py:11/:268-269），slay_command_ui.py:331/:335 用它决定商店图标与标题。
   * 不是 game_mode 的 "adventure"（标准模式）；由 session.py 的 route emit 发。
   */
  adventureMode?: boolean;
  /** ctx.slay_config['developer_mode'] —— merchant_open 的开发者旁路（slay_expedition.py:829）。 */
  developerMode?: boolean;
  activeAct: number | null;
  viewAct: number | null;
  sectors: { id: number; name: string; enabled: boolean }[];
  sector: string;
  support: GearSlot[];
  pending: GearSlot[];
  unclaimed: number;
  gearEnabled: boolean;
  outdated: boolean;
  dataIssue: string;
  floor: number;
  supplies: GearSlot[];
  relics: GearSlot[];
  capacity: number;
  prepared: number;
  /**
   * 主菜单「前言」正文 = Kivy 的 manager.slay_briefing_text
   * （slay_home.py:226-236 ← slay_theme.py:466），源与 briefing 帧的 briefingText
   * 同一个常量（slay_launcher.BRIEFING_TEXT），由 session.py 的 route emit 发出。
   */
  prefaceText?: string;
  /** ctx.slay_state_loaded（worlds/sc2/slay_the_starcraft.py:2665-2671 的 state_ready）——merchant_open 的门槛。 */
  stateReady?: boolean;
  /** 旅程名 = manifest 的 save_name（slay_launcher.py:1682 manager.slay_run_name）。 */
  runName?: string;
  /**
   * 冒险完成总结正文 = slay_expedition.summary(s, ctx) 的原文（slay_expedition.py:1004-1015），
   * 一行一句：「标签: 值」，军费行是「累计获得军费：N」。累计军费、普通/高危/BOSS 关卡与
   * 军需补给点/信号点/小贩站的计数、获得军需品/单位/升级全在这一串里 —— 前端只排版，不拼数字
   * （route 帧的 chart 只有当前星区，按它累加会少算别的星区）。
   * 发帧条件与 Kivy 的弹窗同一组事实（slay_command_ui.py:1617-1626）：adventureMode、旅程已载入、
   * 没有前沿节点、没有待领的战中补给；未完成时是空串。
   */
  summary?: string;
}

/** 商店「详情」的相关科技：inventory.py:84-86 的行形状 + event_detail 的机器键（event_copy.py:12-16）。 */
export interface ShopRelatedTech {
  /** event_detail 的键（"item:<AP 物品名>"），点开条目详情直接发这个。 */
  key: string;
  name: string;
  description?: string;
  owned?: boolean;
  icon?: string | null;
  /** item_visuals 的 grade 档位（slay_item_quality.grade 返回 1–5）。 */
  quality?: number;
}

export interface ShopRow {
  /** 机器键（shop.py snapshot 的 itemId，如 shop::slots / unit::Marine）；老 fixture 里没有，回退看 name。 */
  itemId?: string;
  /** 显示名（后端发的是 tr(s.shop_entry_display_name(name))，不是机器键）。 */
  name: string;
  title?: string;
  description?: string;
  icon?: string | null;
  quality?: string;
  price?: number;
  token?: string;
  eligible?: boolean;
  status?: string;
  category?: string;
  /** shop.py:110-113 发的相关科技（display_related_tech）；只对有 AP 物品表的行计算。 */
  related?: ShopRelatedTech[];
  /**
   * shop.py:116-122 的 group：tr(group) 的分组标题，Kivy 卡片 metadata 行显示的就是它
   * （slay_command_ui.py:256-261 的 tr(category)）；category 是机器键（technology/relic/…）。
   */
  group?: string;
  /**
   * shop.py:116-122 的 bought：本局已购买次数（slay_adventure_gear.py:560 的
   * (bought, eligible, price) 元组首项；install_slay.py:2679-2683 用它把按钮写成
   * PURCHASED / Buy Again）。**不是持有数**：持有数见下面的 holding（shop.py:158-167）。
   */
  bought?: number;
  /**
   * shop.py:158-167 的 holding：Kivy holding_text(entry) 的原样输出（slay_command_ui.py:219-222），
   * 入参 entry 的键来自 inventory_rows（canonical_name / total，slay_the_starcraft.py:5913-5935）。
   * 有等级 →「等级：N」、可叠加 →「持有 ×N」，其余 →「已获得 / 未获得」（:124 的 Owned / Not Owned）。
   */
  holding?: string;
  /**
   * shop.py:158-167 的 origin：Kivy origin_text(entry) 的原样输出（slay_command_ui.py:224-230），
   * 「来源：军需品 N · 商店 M」；遗物/祝福/无来源时是空串（前端按非空才显示）。
   */
  origin?: string;
  /**
   * actions/inventory.py 的 salvage：该行 token 记的机器键在 slay_dehaka_genetics.salvage_choices 里。
   * Kivy 的同一条件在 slay_command_ui.py:546-548（只在仓库出现，商店不显示）。
   */
  salvage?: boolean;
}

export interface ShopFrame {
  credits: number;
  creditFloor: number;
  refreshPrice: number;
  refreshToken: string;
  rows: ShopRow[];
  /** slay_adventure_shop.expansion：已买断的商品栏位数（冒险模式之外不带这两个键）。 */
  slots?: number;
  /** slay_adventure_shop.price(EXPAND)：750 + 500 × slots。 */
  slotsPrice?: number;
  sections?: { title: string; names: string[] }[];
  commander: string;
  canRefresh: boolean;
  sale?: boolean;
  running: boolean;
}

/** slay_raynor_bounty._build_reward 的六种奖励。 */
export interface BountyReward {
  kind: "credits" | "support" | "unit" | "merc_perm" | "relic" | "hyperion" | string;
  label: string;
  credits?: number;
  quality?: number;
}

/** slay_raynor_bounty._make_bounty 的一条委托。 */
export interface Bounty {
  id: string;
  tier: number;
  kind: string;
  kind_code: number;
  target: number;
  boss_idx: number;
  unit_link: string;
  title: string;
  description: string;
  reward: BountyReward;
  penalty: number;
  cancel_fee: number;
  penalties_paid: number;
}

/** slay_raynor_bounty.snapshot：facility.snapshot 的 bounty 分支（仅 raynor）。 */
export interface BountyFrame {
  maxActive: number;
  refreshCost: number;
  canRefresh: boolean;
  active: Bounty[];
  board: Bounty[];
  history: string[];
}

/** 凯瑞甘 / 斯托科夫：TRAITS（slay_commanders.py:449-450）经 kerrigan_build 的分配结果。 */
export interface TraitRow {
  key: string;
  name: string;
  /** 已投入点数。 */
  points: number;
  /** 当前总增量 = 每点增量 × 点数（可为负：攻击间隔 -0.1）。 */
  delta: number;
  /** 每点增量（TRAITS 的第三列）。 */
  step: number;
  /** 还有剩余点数可加，且未到上限（攻击间隔至多 14 点）。 */
  add: boolean;
}

/** 阿塔尼斯：unity() 的四阵营兵种数（slay_commanders.py:16 FACTIONS）。 */
export interface FactionRow {
  key: string;
  name: string;
  count: number;
  /** 全军增益 = count × FACTIONS[key][3]。 */
  bonus: number;
}

/** 斯托科夫：slay_stukov.bonuses 的感染加成计数。 */
export interface StukovBonuses {
  enabled: number;
  terran: number;
  zerg: number;
  infested: number;
}

export interface ShellFrame {
  commander: string;
  credits: number;
  creditFloor: number;
  permissions: unknown[];
  offers: unknown[];
  services?: ShopRow[];
  /** raynor 的悬赏板；其他指挥官不带。 */
  bounty?: BountyFrame | null;
  /** 凯瑞甘 / 斯托科夫：进化等级与上限（kerrigan_build + slay_overmind.level_cap）。 */
  level?: number;
  levelCap?: number;
  /** 剩余可分配点数。 */
  remaining?: number;
  traits?: TraitRow[];
  /** 阿塔尼斯：星灵团结四阵营。 */
  factions?: FactionRow[];
  /** 斯托科夫：感染文化已培养数 / 容量上限 / 每项军费（slay_stukov_culture.status）。 */
  used?: number;
  capacity?: number;
  fee?: number;
  /** 斯托科夫：感染加成的兵种计数。 */
  bonuses?: StukovBonuses;
  /** 斯托科夫：CULTURES 逐项经 quote_row 发的报价行。 */
  cultures?: unknown[];
  running: boolean;
}

export interface ChoiceOption {
  id: string;
  title: string;
  description: string;
  available: boolean;
  /** reward_card / event_option 的徽章位：card_fields 的 group（「遗物」「政策卡 · 军事」）。 */
  badge?: string;
}

export interface ChoicesFrame {
  mission: number;
  title: string;
  scene: "gift" | "event" | "outcome" | string;
  preview?: boolean;
  /** 页头军费（实时值，rules.credits(ctx)；Kivy 的 event_shell 也读同一处）。 */
  credits?: number;
  art?: string;
  story?: string;
  options: ChoiceOption[];
}

/** 出战简报（session.py 的 show_briefing）。 */
export interface BriefingFrame {
  mission: number;
  title: string;
  /** 任务的世界名 = info.mission_name（session.py 的 show_briefing；星球贴图取它）。 */
  world?: string;
  preview?: boolean;
  canSkip?: boolean;
  race?: string;
  sector?: string;
  /**
   * 战役简介正文 = Kivy 的 manager.slay_briefing_text
   * （slay_launcher.BRIEFING_TEXT，zhCN 由 slay_zhcn.json 的整段译文给出）。
   */
  briefingText?: string;
}

export interface NoticeFrame {
  message: string;
}

export interface ReadyFrame {
  port: number;
}

/** slay_events.effect_history 的一行（事件效果历史 / 指挥官常驻效果）。 */
export interface EffectRow {
  event?: string;
  option?: string;
  name?: string;
  description?: string;
  lifetime?: "permanent" | "temporary" | string;
  /** temporary 的剩余战斗数。 */
  remaining?: number;
  /** temporary 的总战斗数。 */
  duration?: number;
  source?: string;
  id?: string;
  effect?: string;
  value?: string | number;
  [key: string]: unknown;
}

export interface EffectsFrame extends Envelope<"effects"> {
  rows: EffectRow[];
}

/**
 * 蒙斯克帝国财政与政策帧：slay_mengsk_statecraft.ui_snapshot 的返回 + session emit 的 running。
 * 字段全部来自 ui_snapshot；mengsk_fiscal / mengsk_policy 两个事件共用同一形状。
 */
export interface MengskBand {
  code: number;
  name: string;
  color: string;
  summary: string;
  people_buffs: number;
  drop_interval: number;
  drop_count: number;
  penalty_mutators: number;
  rebel_interval: number;
}

export interface MengskSlider {
  key: string;
  title: string;
  subtitle: string;
  active: boolean;
  /** 1..9；ui_snapshot 里已 clamp 过。 */
  level: number;
  tierName: string;
  delta: number;
  effect: string;
  mutinyWarning: boolean;
  ownedList: string;
}

export interface MengskBreakdown {
  rgDelta: number;
  trDelta: number;
  secDelta: number;
  taxDelta: number;
  govPolDelta: number;
  interest: number;
  deficitLabel: string;
  netCredits: number;
  netStability: number;
}

/** 政策卡：slots[].equipped 带 slotLabel，ownedPolicies[] 带 slot/slotName/slotColor/equipped/compatibleSlots。 */
export interface MengskPolicyCard {
  id: string;
  zh: string;
  desc: string;
  icon: string;
  quality: number;
  rarity: string;
  color: string;
  slot?: string;
  slotName?: string;
  slotColor?: string;
  slotLabel?: string;
  equipped?: boolean;
  compatibleSlots?: number[];
}

export interface MengskSlot {
  index: number;
  slotType: string;
  slotName: string;
  slotColor: string;
  equipped: MengskPolicyCard | null;
}

export interface MengskFrame extends Envelope<"mengsk_fiscal" | "mengsk_policy"> {
  credits: number;
  overdraftLimit: number;
  creditFloor: number;
  stability: number;
  band: MengskBand;
  sliders: MengskSlider[];
  breakdown: MengskBreakdown;
  modifiers: { label: string; battles: number }[];
  history: string[];
  government: { id: string; act: number; zh: string; icon: string; desc: string; slotCount: number };
  slots: MengskSlot[];
  topbarSkills: MengskPolicyCard[];
  ownedPolicies: MengskPolicyCard[];
  totalCatalogCount: number;
  floorsDone: number;
  nextDraftIn: number;
  pendingCount: number;
  running: boolean;
}

/** 进化腔帧：primal_chamber.PrimalChamber.snapshot 的返回 + session emit 的 visit/message。 */
export interface PrimalSlot {
  id: string;
  name: string;
  zone: string;
  anchor: string;
  module: string;
  choices: string[];
}

export interface PrimalGene {
  module: string;
  expression: string;
}

export interface PrimalUnit {
  id: string;
  name: string;
  icon: string;
  kind: string;
  unlocked: boolean;
  core: {
    name: string;
    description: string;
    traits: { native_id: string; name: string; description: string; activation: string }[];
  };
  slots: PrimalSlot[];
  expressions: string[];
  genes: PrimalGene[];
  choices: string[];
  /** 当前单位能装进任一槽位的模块 id（primal_chamber.py 用 slay_dehaka_genetics.compatible 算）。 */
  compatible?: string[];
  used: number;
  cost: { minerals: number; gas: number };
  bonuses: string;
  special_bonuses: { name: string; text: string }[];
  recessive_bonuses: { name: string; text: string }[];
}

export interface PrimalModule {
  name: string;
  description: string;
  half: string;
  details: string;
  kind: string;
  dominantCost: { minerals: number; gas: number };
  recessiveCost: { minerals: number; gas: number };
  icon: string;
  quality: number;
  count: number;
  spare: number;
  cost: number;
}

/** primal_error 只有 visit/message，所以 units/inventory 等在错误帧里可能缺席。 */
export interface PrimalFrame extends Envelope<"primal" | "primal_error"> {
  visit: number | null;
  message: string;
  units?: PrimalUnit[];
  inventory?: Record<string, PrimalModule>;
  capacity?: number;
  used?: number;
  limit?: number;
  dirty?: boolean;
}

/** route 帧的开发者事件目录：session.py:307 的 developerEvents（id = slay_events.EVENTS 的键）。 */
export interface DeveloperEventRow {
  id: string;
  title: string;
}

/** route 帧的试玩目录：session.py:307 的 developerBattles（slay_free_select.catalog 的 id/title/race）。 */
export interface DeveloperBattleRow {
  id: number;
  title: string;
  race: string;
}

/**
 * developer_shop 帧：actions/shop.py:16 的 emit 参数是 request + developer_page() 的返回。
 * 行字段来自 shop.py:170-180，token 只在报价有效时是 24 位 hex。
 */
export interface DeveloperShopRow {
  name: string;
  category: string;
  token: string;
  eligible: boolean;
  price: number;
  description?: string;
  icon?: string | null;
  quality?: string;
}

export interface DeveloperShopFrame {
  /** 原样回显命令里的 request（actions/shop.py:16），前端用它关联自己发的请求。 */
  request?: string | null;
  rows: DeveloperShopRow[];
  page: number;
  pages: number;
  total: number;
}

/**
 * 控制台命令帮助的一条：console 帧的 commands（actions/console.py 的 command_table() 用
 * inspect.signature 现取，与 slay_console.py:56-63 的 get_help_text() 同一套规则）。
 * signature 是「<必填> [可选]」的写法，没有参数时是空串。
 */
export interface CommandHelp {
  name: string;
  signature: string;
}

/**
 * launch 帧（battle.py:178 的 emit("launch", accepted=…)）：目前只带 accepted。
 * Kivy 的「正在启动游戏：<关卡>」还要关卡名与 ctx.slay_launch_stage（slay_command_ui.py:1501-1516），
 * 并在游戏连上后由 slay_launch.py:380 清 manager.launching —— Web 后端两者都没有。
 * title 是前端借道 launch 之前那张简报帧的标题（不是后端字段）。
 * TODO(protocol): 后端在 launch 帧里补关卡名与阶段，并补一个「游戏已连上」的帧；
 * 见 screens/home/LaunchOverlay.tsx 的注释。
 */
export interface LaunchFrame {
  accepted: boolean;
  title?: string | null;
}

/* ------------------------------------------------------------------ *
 * 装备档案 / 指挥官详情（本块只追加，不改上面的既有声明）
 * 后端：actions/inventory.py 的 archive()（inventory 帧的 archive 键）
 *       actions/facility.py 的 commander_detail()（facility 帧的 detail 键）
 * ------------------------------------------------------------------ */

/**
 * slay_room_ui.gear_collection(:238-266) 的一格 + gear_details(:192-236) 的正文。
 * storage 就是 slay_adventure_gear.gear() 账本的四个列表（relics/potions/pending/support）；
 * title/description/icon/color/counter 都由后端调 Kivy 的同一批函数算好，前端不重算。
 */
export interface GearEntry {
  /** relic::<effect> / potion::<effect>，与 event_detail 的 item:<…> 同一套键。 */
  key: string;
  storage: "relics" | "potions" | "pending" | "support" | string;
  /** use_material / discard_material 用的一次性令牌（token_hex(12)）。 */
  token: string;
  title: string;
  description: string;
  icon: string | null;
  /** slay_item_quality.grade 的档位。 */
  quality: number;
  /** QUALITIES[grade] 的 #RRGGBB（item_color 的同一张表）。 */
  color: string;
  /** 遗物计数徽章（relic_counter 的 "0/5"）；非遗物是 null。 */
  counter: string | null;
  /** catalog_entry 的 unit_relic / initial_only —— 档案的四档筛选键（Kivy :262）。 */
  unitRelic: boolean;
  initialOnly: boolean;
  /** 已临时禁用（slay_run_options.disabled_items）→ 按钮翻成「下关恢复启用」。 */
  disabled: boolean;
  /** 剧终不可使用（race_override 且 race_change_blocked，Kivy :221-223）。 */
  blocked: boolean;
  /** "" 表示该条目没有可用操作（已准备 / 战斗支援只能丢弃）。 */
  action: "" | "use" | "toggle";
  /** 能丢弃：只有 potions / support 两个槽（Kivy 的 discard_control 对已准备项返回 None）。 */
  canDiscard: boolean;
}

export interface GearArchiveFrame {
  title: string;
  tabs: { id: string; label: string }[];
  filters: { id: string; label: string }[];
  labels: { close: string; use: string; finale: string; disable: string; restore: string; discard: string };
  empty: string;
  entries: GearEntry[];
}

/** 指挥官图标格的一格（slay_commander_ui.SupplyIcon 的 tooltip 正文 + open_link 的键）。 */
export interface CommanderSupply {
  /** event_detail 的键（item:<AP 物品名>）。 */
  key: string;
  name: string;
  description: string;
  icon: string | null;
}

/**
 * 指挥官详情：slay_commander_ui.build_page(:120-262) 的字段。
 * 立绘/背景/种族图标是 /assets/commanders 下的同名文件；清单一律来自
 * slay_commanders.forbidden_items / supply_groups（前端不重算）。
 */
export interface CommanderDetailFrame {
  id: string;
  name: string;
  races: string[];
  raceLabel: string;
  portrait: string;
  icon: string;
  background: string;
  /** slay_commander_ui.py:92 的 accents 三元组转成的 #RRGGBB。 */
  accent: string;
  raceIcons: string[];
  /** 「初始兵种」/「初始军团」（德哈卡）。 */
  unitLabel: string;
  startingUnit: { key: string; label: string; markup: string; icon: string | null };
  startingRelic: {
    key: string; title: string; description: string; icon: string | null;
    quality: number; color: string; qualityLine: string;
  };
  forbidden: { title: string; count: number; items: CommanderSupply[] };
  supplies: {
    title: string; count: number; empty: string;
    groups: { id: string; label: string; count: number; items: CommanderSupply[] }[];
  };
  consumables: { title: string; count: number; items: CommanderSupply[] };
}

/** 追加到 ShopFrame：装备档案（inventory 帧的 archive 键；Kivy 的 gear_collection）。 */
export interface ShopFrame { archive?: GearArchiveFrame | null; }

/** 追加到 ShellFrame：指挥官详情（facility 帧的 detail 键；Kivy 的 build_page）。 */
export interface ShellFrame { detail?: CommanderDetailFrame | null; }

