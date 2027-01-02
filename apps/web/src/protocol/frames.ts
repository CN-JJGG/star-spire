/**
 * 帧类型 —— 照 基线源代码/Archipelago/session.py 的 emit() 抄（PORT-CONTRACT §3）。
 *
 * 必填判定口径（逐帧证据见 docs/parity/FRAMES-REQUIRED.md）：
 * - 必填 = 后端每个发射点都无条件带这个键。emit(**snapshot()) 的展开同样无条件，
 *   少一个键后端自己先 KeyError。
 * - 可选 = 只在某个分支 / 某个 commander 才带。读之前先判判别键（commander / scene / command），
 *   不使用 ?? 默认值兜底：那会把「后端没发」伪装成「军费 0」「背包为空」。
 */

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Dict = { [key: string]: Json };

/**
 * session.py:11-12 —— emit() 固定带 event。
 * seq 不是后端字段：服务端帧里没有，由 session/connect.ts:68,114 收到后补（:20 同源注释）。
 */
interface FrameBase {
  event: string;
  seq: number;
}

export interface WalletFrame extends FrameBase {
  event: "wallet";
  credits: number;
  creditFloor: number;
}

interface SupportStatus {
  support: GearSlot[];
  unclaimed: number;
  gearEnabled: boolean;
}

export interface SupportFrame extends FrameBase, SupportStatus {
  event: "support";
}

/** route_view.py:45-52 —— 星图节点，键名逐个照 chart.append(dict(...)) 抄。 */
export interface ChartNode {
  id: number;
  layer: number;
  lane: number;
  /** route_view.py:46 —— node.get("route_x")：地图数据没有这个键时是 null。 */
  x: number | null;
  next: number[];
  name: string;
  playerRace?: string | null;
  world: string;
  preview: boolean;
  kind: "battle" | "gift" | "mystery" | "event" | "chest" | "merchant" | string;
  boss: boolean;
  risk: boolean;
  free: boolean;
  frontier: boolean;
  state: "open" | "done" | "locked";
}

/** session.py:394-407 —— report_snapshot() 的整帧；这些键全在同一个 dict(...) 里，无一可选。 */
export interface RouteFrame extends FrameBase, SupportStatus {
  event: "route";
  /** 存档清单中的旅程名。旧版回放帧可能缺失。 */
  journeyName?: string;
  /** facility.py:19-21 —— "dehaka"，否则 recruitment_id(...)（六指挥官之一）。 */
  commander: string;
  running: boolean;
  credits: number;
  creditFloor: number;
  mengskPending: number;
  /** This journey uses the experimental Stukov rules. */
  stukovLab?: boolean;
  leviathanPending?: number;
  stukovAscensionPending?: number;
  stukovResearchPending?: number;
  /** session.py:373-374 —— 三个键总是齐（:374 的初始馈赠硬写 name）。 */
  missions: { id: number; kind: string; name: string }[];
  chart: ChartNode[];
  /** session.py report_snapshot() —— 这一局是否已通关一周目（终局首领已击败）；旧夹具可能没有。 */
  cleared?: boolean;
  developerEvents: Dict[];
  developerBattles: Dict[];
  freeSelect: boolean;
  /** session.py:399 —— 指挥官定义里的 race，否则 races 配置的第一项。 */
  race: "terran" | "zerg" | "protoss";
  mode: string;
  /** session.py:378-380 —— 非远征（adventure 关闭）时 act 就是 None，null 照样发。 */
  activeAct: number | null;
  viewAct: number | null;
  sectors: { id: number; name: string; enabled: boolean }[];
  sector: string;
  pending: GearSlot[];
  /**
   * session.py:536 —— emit("route", …) 的 rewardsPending=pending_rewards：仍待领取的战斗奖励
   * （战后补给 / 抽取 / 帝国批示），数量来自 rewards.pending()。胜利结算不依赖它：
   * 队列没清也能推进星图。
   */
  rewardsPending: number;
  /**
   * session.py report_snapshot() —— 上一场没打赢（失败或意外退出）的关卡 ID；
   * 结算完、或重新开始本关后是 null。旧夹具可能没有这个键。
   */
  failedBattle?: number | null;
  floor: number;
  supplies: GearSlot[];
  relics: GearSlot[];
  capacity: number;
  prepared: number;
}

/** session.py:388-391 —— 支援 / 待领取 / 军需 / 遗物条目；四个键都无条件。 */
export interface GearSlot {
  name: string;
  /** gear.catalog_entry(...).get("icon")：没有图标就是 null，不是缺键。 */
  icon: Json;
  detail: string;
  /** 只有 relics 组算计数器，其余固定 null。 */
  counter: number | null;
}

export interface NoticeFrame extends FrameBase {
  event: "notice";
  message: string;
}

export interface ConsoleFrame extends FrameBase {
  event: "console";
  message: string;
}

export interface ErrorFrame extends FrameBase {
  event: "error";
  message: string;
}

/** 读取存档 / 启动会话进度；session.py 在启动各阶段推送，首帧星图到来即结束加载。 */
export interface LoadingFrame extends FrameBase {
  event: "loading";
  stage: string;
  /** 0–100；缺省时按不确定进度显示。 */
  percent?: number;
  /** 从会话启动开始已等待的秒数（发出该帧时）。 */
  elapsed?: number;
  detail?: string;
}

/**
 * 终局胜利（一周目通关）结算帧 —— session.py 的 finish_pending_victory() 在终局胜利落盘后发一次。
 * 前端据此切到通关结算画面；服务端据此记一次通关并解锁下一位指挥官。
 */
export interface VictoryFrame extends FrameBase {
  event: "victory";
  commander: string;
  mode: string;
  name: string;
  seed: number;
  difficulty: string;
  /** 本周目打赢的战斗场数。 */
  battles: number;
  /** 其中首领战数量。 */
  bosses: number;
  credits: number;
  /** 从创建旅程到通关的秒数（创建时间读不到时为 0）。 */
  durationSeconds: number;
  /** 是否实际游玩（played=false 表示跳关/作弊跳过；同样计入通关解锁）。 */
  played: boolean;
}

export interface LaunchFrame extends FrameBase {
  event: "launch";
  accepted: boolean;
}

export interface LaunchStatusFrame extends FrameBase {
  event: "launch_status";
  stage: string;
  cancelToken?: string | null;
  elapsed?: number;
  /** 当前子步骤说明（例如“模组 2/6 …”）；旧帧可能没有。 */
  detail?: string;
  /** 确定进度：当前步/总步数；缺失时只显示阶段与已等待时间。 */
  current?: number;
  total?: number;
}

/**
 * 单关结算帧 —— session.py 的 finish_pending_victory() 在任意一场战斗胜利落盘后发一次
 * （终局胜利走 VictoryFrame，不发这个）。前端据此弹出关卡结算页面。
 */
export interface SettlementFrame extends FrameBase {
  event: "settlement";
  commander: string;
  mission: number;
  /** 关卡名（已翻译）。 */
  title: string;
  /** 区域名（标准模式没有区域时为空串）。 */
  sector: string;
  /** 1 起算的层数。 */
  floor: number;
  boss: boolean;
  risk: boolean;
  /** 本关军费奖励。 */
  reward: number;
  /** 结算后的军费余额。 */
  credits: number;
  /** 本周目已通关的战斗场数（含本关）。 */
  battles: number;
  /** 是否实际游玩（played=false 表示跳关/作弊跳过；同样计入通关解锁）。 */
  played: boolean;
}

/** acquired 帧里一条获取的类别；与 ui/acquisition.tsx 的 AcquiredItemKind 是同一组字面量。 */
export type AcquiredKind =
  | "unit"
  | "tech"
  | "relic"
  | "potion"
  | "support"
  | "blessing"
  | "unlock"
  | "item";

/** 批内一条获取。id 只保证在**同一批**里唯一（同名的多张卡可能同 id）。 */
export interface AcquiredEntry {
  id: string;
  kind: AcquiredKind;
  name: string;
  description?: string;
  /** 图标名或 public/ 相对路径；后端取不到时是 null。 */
  icon?: string | null;
  /** 品质色（0/2/3/4/5/6/7/8/9，沿用 Market.cs 的品质映射）。 */
  quality?: number;
  /** 一次获得多份时显示 ×N。 */
  count?: number;
  /** 条目自己的来源，例如「银炉」「巨型胶囊」。 */
  source?: string;
}

/**
 * 获取物品提示帧 —— 一次获取（商店购买、设施解锁、奖励结算…）汇总成一帧发给前端。
 *
 * 前端用独立于浮窗栈的居中弹窗展示（ui/acquisition.tsx + shell/AcquisitionBridge.tsx）：
 * batch 是这一批的唯一键，同一批只提示一次；一次获取的全部条目都在 items 里，一窗列完。
 */
export interface AcquiredFrame extends FrameBase {
  event: "acquired";
  /** 批次唯一键（前端按它去重，重连/重发同一批不重弹）。 */
  batch: string;
  /** 这一批的总体来源（条目自己的 source 优先）。 */
  source?: string;
  items: AcquiredEntry[];
}

/** 传输层追加：会话进程退出（server/slay_web/session.py:84），之后 /frames 返回 410。 */
export interface ClosedFrame extends FrameBase {
  event: "closed";
  code: number;
}

export interface SavePromptFrame extends FrameBase {
  event: "save_prompt";
  name: string;
}

export interface RefreshToken {
  id: string;
  count: number;
}

/** rewards.py:53-56 —— 抽取帧的「军需掉落」条目（键比选项卡多一个 kind）。 */
export interface DropOption {
  id: string;
  title: string;
  /** 消耗品 / 遗物（rewards.py:50）。 */
  kind: string;
  description: string;
  quality: number;
  icon: string | null;
}

/**
 * 选项卡。三种发射器装饰不同，可选字段各自标了出处：
 * - 卡面（quality / rarity / color / group / icon）：rewards.py:8-14 card_fields()、
 *   supply_cache.py:14、session.py:355-357（阶层馈赠）
 * - available：只有事件场景带（session.py:727、:772）
 * 事件场景（session.py:737/785）的 option 没有卡面字段，读之前先判帧的 scene。
 */
export interface ChoiceOption {
  id: string;
  title: string;
  description: string;
  quality?: number;
  rarity?: string;
  color?: string;
  group?: string;
  icon?: string;
  /** session.py:356 —— 只有「阶层馈赠」抽取卡带 unit(rules, name)。 */
  unit?: Json;
  /** session.py:727 / :772 —— 只有事件场景带「当前是否可选」。 */
  available?: boolean;
  /** 帝国政务简报中不可执行的选项。 */
  disabled?: boolean;
}

/** session.py:346/360/474/737/785 都带 mission；rewards/supply_cache 发 0 或 mid。 */
interface ChoicesBase extends FrameBase {
  event: "choices";
  mission: number;
  title: string;
  options: ChoiceOption[];
  briefingTitle?: Json;
  briefingStory?: Json;
}

/**
 * 战后奖励 / 抽取（session.py:320、:481 → rewards.snapshot()）。
 * 判别键 command="reward"。
 */
export interface RewardChoicesFrame extends ChoicesBase {
  command: "reward";
  /** rewards.py:63 恒为 cards；:110 按 card_picker 给 cards|list。 */
  layout: "cards" | "list";
  unit: boolean;
  /** rewards.py:63-64 有 checkpoint 行时是 dict（count 可以是 0）；:110 可能显式 null。 */
  refresh: RefreshToken | null;
  /** 纯战后掉落一并领取，选卡帧的 drops 则是随卡附赠的物品。 */
  claimAll?: boolean;
  drops?: DropOption[];
  scene?: undefined;
  preview?: undefined;
  art?: undefined;
  story?: undefined;
  ancient?: undefined;
  navigation?: { id: string; title: string }[];
}

/** 待领取物资（session.py:474）。判别键 command="collect"。 */
export interface CollectChoicesFrame extends ChoicesBase {
  command: "collect";
  layout?: undefined;
  scene?: undefined;
  preview?: undefined;
  art?: undefined;
  story?: undefined;
  ancient?: undefined;
  navigation?: undefined;
  refresh?: undefined;
  drops?: undefined;
}

/** 阶层馈赠抽取（session.py:360-361）。判别键 command="choose"。 */
export interface GiftCatalogChoicesFrame extends ChoicesBase {
  command: "choose";
  layout: "cards";
  /** session.py:361 硬写 unit=False。 */
  unit: false;
  /** session.py:358-359 —— 仅当有上一页/下一页时非空。 */
  navigation: { id: string; title: string }[];
  scene?: undefined;
  preview?: undefined;
  art?: undefined;
  story?: undefined;
  ancient?: undefined;
  refresh?: undefined;
  drops?: undefined;
}

/** 军需补给点（supply_cache.py:21-23、session.py:700/707）。既无 scene 也无 command。 */
export interface SupplyChoicesFrame extends ChoicesBase {
  layout: "cards";
  preview: boolean;
  /** supply_cache.py:21 硬写 unit=False。 */
  unit: false;
  /** supply_cache.py:22 —— 无可选卡时给一条「完成补给」。 */
  navigation: { id: string; title: string }[];
  /** supply_cache.py:23 —— preview 打开或未启用装备系统时显式 null。 */
  refresh: RefreshToken | null;
  scene?: undefined;
  command?: undefined;
  art?: undefined;
  story?: undefined;
  ancient?: undefined;
  drops?: undefined;
}

/** 初始馈赠场景（session.py:346）。判别键 scene="gift"。 */
export interface GiftSceneChoicesFrame extends ChoicesBase {
  scene: "gift";
  /** session.py:339-345 —— "ouros" / "overmind" / "tassadar"，总是有值。 */
  ancient: string;
  story: string;
  layout?: undefined;
  command?: undefined;
  preview?: undefined;
  art?: undefined;
  navigation?: undefined;
  refresh?: undefined;
  drops?: undefined;
}

/** 事件场景（session.py:737、:779）。判别键 scene="event"。 */
export interface EventSceneChoicesFrame extends ChoicesBase {
  scene: "event";
  preview: boolean;
  /** definition.get("scene_art") or get("illustration", "")，可能是空串。 */
  art: string;
  story: string;
  layout?: undefined;
  command?: undefined;
  ancient?: undefined;
  navigation?: undefined;
  refresh?: undefined;
  drops?: undefined;
}

/** 事件结算（session.py:785）。判别键 scene="outcome"；options 恒为空数组。 */
export interface OutcomeSceneChoicesFrame extends ChoicesBase {
  scene: "outcome";
  art: string;
  story: string;
  layout?: undefined;
  command?: undefined;
  preview?: undefined;
  ancient?: undefined;
  navigation?: undefined;
  refresh?: undefined;
  drops?: undefined;
}

export type ChoicesFrame =
  | RewardChoicesFrame
  | CollectChoicesFrame
  | GiftCatalogChoicesFrame
  | SupplyChoicesFrame
  | GiftSceneChoicesFrame
  | EventSceneChoicesFrame
  | OutcomeSceneChoicesFrame;

/**
 * 战前军费分解 —— 不是数字。基线算法在
 * _素材库/Runtime/Archipelago/slay_mission_briefing.py:85-90，形状见 scripts/frames_scene.py:64
 * 与 docs/frames/briefing.jsonl（base / severity / factor / adjustment）。
 * 前端目前不读它（docs/PARITY-FIELDS.md），但缺这个键后端会 KeyError。
 */
export type BriefingCredits = Dict;

/**
 * session.py:220-226 —— 战前简报。factors / equipment / events 来自 battle_rows()（恒为 list），
 * checkpoints 与 credits 来自 mission_model()；字段名与 WPF 侧逐字一致（WPF 按名字读）。
 */
export interface BriefingFrame extends FrameBase {
  event: "briefing";
  preview: boolean;
  mission: number;
  title: string;
  english: string;
  world: string;
  /** developer_skip_battles 且该关在 frontier 上时才可跳过 */
  canSkip: boolean;
  /** 本关上一场没打赢（失败或意外退出）：关卡界面提供「临阵退缩 / 溜了溜了」两个跳过按钮。 */
  failed?: boolean;
  /** 无尽模式的楼层 token，非无尽为 -1 */
  floorToken: number;
  race: string;
  enemyRaces?: string[];
  sampleRewards?: string[];
  protossResearchReward?: boolean;
  protossResearchProgress?: number | null;
  sector: string;
  floor: number;
  difficulty: string;
  /** 「已通关 · 试玩」/「首领战斗」/「高危战斗」/「普通战斗」 */
  kind: string;
  reward: number;
  credits: BriefingCredits;
  factors: Json[];
  equipment: Json[];
  events: Json[];
  checkpoints: Json[];
}

/** facility.py:82-87 —— 一行报价；inventory.py:6-10 无条件补 quality / icon。 */
export interface FacilityQuote {
  /** 进化序列中虫母招募报价对应的议会编号。 */
  queenId?: string;
  token: string;
  name: string;
  description: string;
  price: number;
  eligible: boolean;
  status: string;
  quality: number;
  /** local_item_icon(...) 取不到时是 null。 */
  icon: string | null;
}

/** facility.py:131-133 —— 凯瑞甘 / 斯托科夫的属性点行。 */
export interface TrainingRow {
  id:string;name:string;description:string;price:number;icon:string|null;level:number;
  status:string;token:string;undo?:string;owned:boolean;source:"new"|"legacy";
  category:"manual"|"auto"|"passive";
}
export interface TrainingExtra extends Omit<TrainingRow, "source" | "category"> {
  source: "extra";
  category: "consumable" | "queen";
  quality: number;
}
export interface TrainingFrame {
  cycle:number;revision:number;rows:TrainingRow[];spent:number;
  extras?: TrainingExtra[];
}

export interface TraitRow {
  cap: number;
  key: string;
  name: string;
  points: number;
  delta: number;
  step: number;
  add: boolean;
}

/** facility.py:135-137 —— 阿塔尼斯四议席。 */
export interface FactionRow {
  key: string;
  name: string;
  count: number;
  bonus: number;
}

/**
 * facility.py:89-143 的 snapshot —— 六指挥官共用同一个外壳（下面这层），
 * 按 commander 各自带字段，判别联合由此而来：
 * 雷诺带 bounty，德哈卡带 services，斯托科夫带 used/capacity/fee/bonuses/cultures，
 * 凯瑞甘/斯托科夫带 level/levelCap/remaining/traits，阿塔尼斯带 factions。
 */
interface FacilityBase extends FrameBase {
  event: "facility";
  /** facility.py:19-21 —— "dehaka"，否则 recruitment_id(...)；session.py:542 只在真值时才发帧。 */
  commander: string;
  credits: number;
  creditFloor: number;
  /** session.py:546/566 —— 本关开打后（battle_committed）同样是 true。 */
  running: boolean;
  /** facility.py:98/110/120 —— 只有雷诺与蒙斯克有内容，其余恒为空数组（键照样在）。 */
  permissions: FacilityQuote[];
  /** facility.py:138-142 —— 恒在，可能是空数组。 */
  offers: FacilityQuote[];
}

/** facility.py:99-103 —— 只有德哈卡带 services（原始进化腔的入口）。 */
export interface DehakaFacilityFrame extends FacilityBase {
  commander: "dehaka";
  services: FacilityQuote[];
}

/** facility.py:104-114 —— 雷诺：permissions + 悬赏板；抓取失败时显式发 None（:113-114），键仍在。 */
export interface RaynorFacilityFrame extends FacilityBase {
  commander: "raynor";
  bounty: Json | null;
}

/** facility.py:115-120 —— 蒙斯克只有 permissions，其余字段一概不发。 */
export interface MengskFacilityFrame extends FacilityBase {
  commander: "mengsk";
}

/** facility.py:121-128 —— 斯托科夫：感染点数 + 文化 + 等级（:129-133）。 */
export interface StukovFacilityFrame extends FacilityBase {
  commander: "stukov";
  used: number;
  capacity: number;
  fee: number;
  bonuses: Json;
  cultures: FacilityQuote[];
  capacityOffer?: FacilityQuote;
  level: number;
  levelCap: number;
  remaining: number;
  traits: TraitRow[];
  training?: TrainingFrame|null;
  lab?: StukovLabFrame;
}

export interface StukovLabFrame {
  freeGrafts?: boolean;
  used: number;
  capacity: number;
  rawSamples: { id: string; name: string; count: number }[];
  protossResearchProgress?: { current: number; required: number } | null;
  protossResearch: {
    id: string;
    pending: number;
    options: { id: string; name: string; icon: string; hosts: string[]; token: string }[];
  } | null;
  hero?: {
    tier: number;
    level: number;
    levelCap: number;
    plagues: {
      id: string;
      name: string;
      description: string;
      icon?: string;
      selected: boolean;
      token: string | null;
    }[];
    stages: { level: number; name: string }[];
    primal?: { level: number; unlocked: boolean; name: string; icon: string; description: string };
    ascensions?: {
      title: string;
      level: number;
      available: boolean;
      options: {
        id: string;
        name: string;
        description: string;
        icon: string;
        selected: boolean;
        token: string | null;
      }[];
    }[];
  };
  hosts: {
    id: string;
    name: string;
    icon?: string;
    ready: boolean;
    clearToken: string | null;
    options: {
      id: string;
      name: string;
      description: string;
      sample: string;
      sampleId: string;
      sampleIcon: string;
      host: string;
      icon?: string;
      load: number;
      free: number;
      selected: boolean;
      reason: string;
      token: string | null;
    }[];
  }[];
  samples: {
    id: string;
    name: string;
    icon: string;
    race: string;
    raceName: string;
    owned: number;
    equipped: number;
    cost: number;
    unlocked: boolean;
    reason: string;
    hosts: { id: string; name: string }[];
    token: string | null;
  }[];
}

/** 旧设施帧没有利维坦字段，进化腔和点数商店仍可独立使用。 */
export interface KerriganFacilityFrame extends FacilityBase {
  commander: "kerrigan";
  leviathan?: import("./leviathan").LeviathanFrame;
  level: number;
  levelCap: number;
  remaining: number;
  traits: TraitRow[];
  training?: TrainingFrame|null;
}

/** facility.py:134-137 —— 阿塔尼斯：四议席。 */
export interface ArtanisFacilityFrame extends FacilityBase {
  commander: "artanis";
  factions: FactionRow[];
}

export interface AbathurFacilityFrame extends FacilityBase {
  commander: "abathur";
  plans: Record<string,import("../ui/assembly").Plan>;
  workshop: import("../ui/assembly").Workshop;
  capacity: number;
  receipt?: string;
  problem?: string;
}

export type FacilityFrame =
  | AbathurFacilityFrame
  | DehakaFacilityFrame
  | RaynorFacilityFrame
  | MengskFacilityFrame
  | StukovFacilityFrame
  | KerriganFacilityFrame
  | ArtanisFacilityFrame;

/* ───── shop / inventory / mengsk / primal / event_detail：判定见 docs/parity/FRAMES-REQUIRED.md §5 ───── */

/** shop.py:99-105 一行货架商品；quality / icon 来自 **item_visuals(...)（inventory.py:6-10），同一个 dict 里，无条件。 */
export interface ShopRow {
  itemId: string;
  name: string;
  group: string;
  category: string;
  price: number;
  locked: boolean;
  lockUsed: boolean;
  canLock: boolean;
  eligible: boolean;
  bought: boolean | number;
  description: string;
  token: string;
  quality: number;
  icon: string | null;
}

/** shop.py:113 / :124 —— 移除单位、丢弃物品的候选项。 */
export interface ShopOption {
  token: string;
  name: string;
}

/** shop.py:128-133 同一个 return dict + session.py:588 补 running。 */
export interface ShopFrame extends FrameBase {
  event: "shop";
  running: boolean;
  credits: number;
  creditFloor: number;
  refreshPrice: number;
  rows: ShopRow[];
  refreshToken: string;
  commander: string;
  removeOptions: ShopOption[];
  discardOptions: ShopOption[];
  removePrice: number;
  canRefresh: boolean;
  developerShop: boolean;
}

/** shop.py:167-169 一行 + session.py:580 回显 request（客户端不传时是 None）。 */
export interface DeveloperRow {
  name: string;
  category: string;
  token: string;
  eligible: boolean;
  price: number;
  description: string;
  quality: number;
  icon: string | null;
}

export interface DeveloperShopFrame extends FrameBase {
  event: "developer_shop";
  request: number | null;
  rows: DeveloperRow[];
  page: number;
  pages: number;
  total: number;
}

/** inventory.py:84-86 —— 单位卡下方的关联科技徽标。 */
export interface RelatedTech {
  count?: number;
  name: string;
  description: string;
  owned: boolean;
  quality: number;
  icon: string | null;
}

/** inventory.py:45-47 / :74-75 的一行；counter 只有遗物/消耗品行给（其余行没有这个键）。 */
export interface InventoryRow {
  counter?: number | string | null;
  progress?: { label: string; current: number; target: number | null }[];
  name: string;
  group: string;
  category: string;
  description: string;
  token: string;
  action: "" | "arm" | "toggle";
  discard: boolean;
  disabled: boolean;
  related: RelatedTech[];
  count: number | string;
  quality: number;
  icon: string | null;
}

/** inventory.py:92 + session.py:593。 */
export interface InventoryFrame extends FrameBase {
  event: "inventory";
  running: boolean;
  rows: InventoryRow[];
  primal: boolean;
  summary: string;
}

/**
 * Backend/slay_mengsk_statecraft.py:1670-1711 ui_snapshot()：两个事件共用同一份快照
 * （session.py:533-535 只换事件名），键全在同一份返回 dict 里 → 全必发。
 */
export interface MengskFrame extends FrameBase {
  event: "mengsk_fiscal" | "mengsk_policy";
  running: boolean;
  credits: number;
  overdraftLimit: number;
  creditFloor: number;
  stability: number;
  band: Dict;
  sliders: Dict[];
  breakdown: Dict;
  modifiers: Dict[];
  history: Json[];
  government: Dict;
  slots: Dict[];
  topbarSkills: Dict[];
  ownedPolicies: Dict[];
  totalCatalogCount: number;
  floorsDone: number;
  nextDraftIn: number;
  pendingCount: number;
}

/** primal_chamber.py:83-124 —— 模块词典的一项。 */
export interface PrimalModule {
  categories?: string[];
  name: string;
  description: string;
  half: string;
  details: string;
  kind: string;
  dominantCost: CostDelta;
  recessiveCost: CostDelta;
  icon: string;
  quality: number;
  count: number;
  spare: number;
  cost: number;
}

/** genetics.unit_cost_delta / module_cost_delta 的形状（PrimalChamber.xaml.cs:296 读 minerals/gas）。 */
export interface CostDelta {
  minerals: number | string;
  gas: number | string;
}

/** PrimalChamber.xaml.cs:425-427 —— 特性既可能是字符串，也可能是 {name, description}。 */
export type CoreTrait = string | { name: string; description: string };

/** PrimalChamber.xaml.cs:430 —— 进化潜能（未解锁的固有特性）。 */
export interface UnlockableTrait {
  name: string;
  requirement: string;
}

/** primal_chamber.py:108/115 —— special / recessive 加成的一行。 */
export interface PrimalBonus {
  name: string;
  text: string;
}

/** primal_chamber.py:96-103 / 118-124 的槽位与基因条目。 */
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

/** primal_chamber.py:118-124 —— 一个单位。 */
export interface PrimalUnit {
  id: string;
  name: string;
  icon: string;
  kind: string;
  unlocked: boolean;
  /** 单位核心：name / description / traits（PrimalChamber.xaml.cs:425-430）。 */
  core: { name: string; description: string; traits: CoreTrait[]; unlockable_traits?: UnlockableTrait[] };
  slots: PrimalSlot[];
  expressions: string[];
  genes: PrimalGene[];
  choices: string[];
  used: number;
  cost: CostDelta;
  bonuses: string;
  special_bonuses: PrimalBonus[];
  recessive_bonuses: PrimalBonus[];
}

/** primal_chamber.py:125-126 + session.py:508。 */
export interface PrimalFrame extends FrameBase {
  event: "primal";
  visit: string;
  message: string;
  units: PrimalUnit[];
  inventory: Record<string, PrimalModule>;
  capacity: number;
  used: number;
  limit: number;
  dirty: boolean;
}

/** session.py:512 —— 只有 visit / message 两个键。 */
export interface PrimalErrorFrame extends FrameBase {
  event: "primal_error";
  visit: string;
  message: string;
}

/** event_copy.py:126-140 —— related[] = key/title/owned + quality/icon。 */
export interface EventDetailFrame extends FrameBase {
  event: "event_detail";
  /** 回显请求的 key（`item:relic::…` 等）：悬停提示据此把帧放回缓存。 */
  key?: string;
  /** 回显请求来源：`hover` = 悬停取说明，不是点击打开的详情。 */
  source?: string;
  title: string;
  description: string;
  quality: number;
  icon: string | null;
  related: { key: string; title: string; owned: boolean; quality: number; icon: string | null }[];
}

/** 其余帧（effects / ready 等）还没收编 —— 屏幕不读的就留在宽松形状里。 */
export interface GenericFrame extends FrameBase {
  event:
    | "effects" | "ready" | (string & {});
  [key: string]: Json;
}

/** 未知帧：保底类型，所有屏幕都应当能忽略它。 */
export type UnknownFrame = FrameBase & Dict;

export type Frame =
  | RouteFrame
  | WalletFrame
  | SupportFrame
  | ChoicesFrame
  | BriefingFrame
  | FacilityFrame
  | NoticeFrame
  | ConsoleFrame
  | ErrorFrame
  | LoadingFrame
  | VictoryFrame
  | SettlementFrame
  | AcquiredFrame
  | LaunchFrame
  | LaunchStatusFrame
  | SavePromptFrame
  | ClosedFrame
  | ShopFrame
  | DeveloperShopFrame
  | InventoryFrame
  | MengskFrame
  | PrimalFrame
  | PrimalErrorFrame
  | EventDetailFrame
  | GenericFrame
  | UnknownFrame;

/** 旧名保留：选项帧就是 ChoicesFrame 的联合。 */
export type OptionsFrame = ChoicesFrame;

export type FrameEvent = Frame["event"];

/**
 * 帧表：按 event 取具体类型，屏幕里 useFrames().latest("route") 就能拿到 RouteFrame。
 *
 * 没有专型的 event（effects / ready / 未知帧）落到 GenericFrame；event 是普通 string 时也是它。
 */
export type FrameOf<E extends string> = [Extract<Frame, { event: E }>] extends [never]
  ? GenericFrame
  : Extract<Frame, { event: E }>;

/** 按事件名归档的帧表（session/store.ts 的 latest）。 */
export type FrameMap = { [K in FrameEvent]?: Extract<Frame, { event: K }> };
