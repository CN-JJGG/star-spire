/**
 * 旅程创建（setup）的字段与常量。
 *
 * 模式/种族文案照抄 slay_setup_layout.build_setup_modules，指挥官名字与种族照抄
 * slay_commanders.COMMANDERS，难度预设逐行照抄 slay_run_options.PRESETS，
 * 请求契约照抄 generate.py 的 generation_options()。
 * 文案一律存 i18n 键（label 字段），渲染时再 t()；逻辑字段（key/race/数值）不变。
 * 本层不生成旅程：只把 RunRequest 交给 onSubmit，由集成方接后端。
 */
import type { Key } from "../../i18n";

export const MODES = [
  { key: "expedition", label: "setup.mode.expedition", detail: "setup.mode.expeditionDetail" },
  { key: "adventure", label: "setup.mode.adventure", detail: "setup.mode.adventureDetail" },
  { key: "endless", label: "setup.mode.endless", detail: "setup.mode.endlessDetail" },
] as const satisfies readonly { key: string; label: Key; detail: Key }[];
export type Mode = (typeof MODES)[number]["key"];

export const RACES = [
  { key: "terran", label: "setup.race.terran" },
  { key: "zerg", label: "setup.race.zerg" },
  { key: "protoss", label: "setup.race.protoss" },
] as const satisfies readonly { key: string; label: Key }[];
export type Race = (typeof RACES)[number]["key"];
/** 种族键 → 词条（选择页卡片与种族面板共用）。 */
export const RACE_KEY = {
  terran: "setup.race.terran",
  zerg: "setup.race.zerg",
  protoss: "setup.race.protoss",
} as const satisfies Record<Race, Key>;

/** GET /commanders 的一行（server.py → actions/facility.py 的 commander_roster()）。 */
export interface CommanderCard {
  id: Commander;
  name: string;
  races: Race[];
  raceLabel: string;
  portrait: string;
  icon: string;
  background: string;
  accent: string;
  raceIcons: string[];
  /** 「初始兵种 X，初始遗物 Y」：游戏数据没有逐指挥官的介绍文案，后端用静态事实拼一行。 */
  description: string;
}

/** slay_commanders.COMMANDERS 的 name / race / races。 */
export const COMMANDERS = [
  { key: "raynor", label: "setup.commander.raynor", race: "terran", races: ["terran"] },
  { key: "kerrigan", label: "setup.commander.kerrigan", race: "zerg", races: ["zerg"] },
  { key: "artanis", label: "setup.commander.artanis", race: "protoss", races: ["protoss"] },
  { key: "mengsk", label: "setup.commander.mengsk", race: "terran", races: ["terran"] },
  { key: "stukov", label: "setup.commander.stukov", race: "terran", races: ["terran", "zerg"] },
  { key: "dehaka", label: "setup.commander.dehaka", race: "zerg", races: ["zerg"] },
] as const satisfies readonly { key: string; label: Key; race: Race; races: readonly Race[] }[];
export type Commander = (typeof COMMANDERS)[number]["key"];
export type CommanderEntry = (typeof COMMANDERS)[number];

/** Kivy slay_commander_ui.py:281-287 的立绘参数：ratio = 图宽/图高，face = 脸位从图顶往下的比例
 * （两者就是 Kivy 的 ratio 与 face_from_top；裁切公式在 setup.css 的 .setup__stage 里）。 */
export const PORTRAIT_FRAMING: Record<Commander, { ratio: number; face: number }> = {
  raynor: { ratio: 727 / 1000, face: 0.13 },
  kerrigan: { ratio: 1028 / 1095, face: 0.26 },
  artanis: { ratio: 990 / 1171, face: 0.31 },
  stukov: { ratio: 1, face: 0.2 },
  mengsk: { ratio: 1, face: 0.16 },
  dehaka: { ratio: 1, face: 0.34 },
};

/** 仅供预览：generate.py → validate_new_commander 拒绝新建旅程。 */
export const PREVIEW_COMMANDERS: readonly Commander[] = ["stukov", "dehaka"];

export const DIFFICULTIES = ["easy", "medium", "hard", "brutal"] as const;
export type Difficulty = (typeof DIFFICULTIES)[number];
/** slay_launcher.py:1340 的英文档位（value.title()）。 */
export const DIFFICULTY_KEY: Record<Difficulty, Key> = {
  easy: "setup.difficulty.easy",
  medium: "setup.difficulty.medium",
  hard: "setup.difficulty.hard",
  brutal: "setup.difficulty.brutal",
};

/** slay_launcher.py:66-68 的六档游戏速度（标签是 Kivy 的英文档位），默认 faster。 */
export const GAME_SPEEDS = [
  { key: "default", label: "Default" },
  { key: "slower", label: "Slower" },
  { key: "slow", label: "Slow" },
  { key: "normal", label: "Normal" },
  { key: "fast", label: "Fast" },
  { key: "faster", label: "Faster" },
] as const satisfies readonly { key: string; label: string }[];
export type GameSpeed = (typeof GAME_SPEEDS)[number]["key"];

export interface Preset {
  id: string;
  label: Key;
  difficulty: Difficulty;
  mutation_frequency: number;
  blessing_frequency: number;
  victory_credit_reward_multiplier: number;
  starting_credits: number;
  item_credit_reward: number;
}

/** slay_run_options.PRESETS 逐行照抄（id、名称、游戏难度、因子、祝福、胜利军费、初始军费、物品军费）。 */
export const PRESETS: readonly Preset[] = [
  { id: "Casual", label: "setup.preset.casual", difficulty: "easy", mutation_frequency: 0.65, blessing_frequency: 1.5, victory_credit_reward_multiplier: 1, starting_credits: 800, item_credit_reward: 75 },
  { id: "Easy", label: "setup.preset.easy", difficulty: "medium", mutation_frequency: 0.85, blessing_frequency: 1.25, victory_credit_reward_multiplier: 1, starting_credits: 800, item_credit_reward: 60 },
  { id: "Standard", label: "setup.preset.standard", difficulty: "hard", mutation_frequency: 1, blessing_frequency: 1, victory_credit_reward_multiplier: 1, starting_credits: 800, item_credit_reward: 50 },
  { id: "Hard", label: "setup.preset.hard", difficulty: "brutal", mutation_frequency: 1, blessing_frequency: 1, victory_credit_reward_multiplier: 1, starting_credits: 800, item_credit_reward: 50 },
  { id: "Brutal", label: "setup.preset.brutal", difficulty: "brutal", mutation_frequency: 1.4, blessing_frequency: 0.8, victory_credit_reward_multiplier: 1, starting_credits: 800, item_credit_reward: 40 },
];

/** 五档徽章贴图：ui_glues_icons_gamemode_difficulty_<档位>.png（slay_run_options.setup_controls）。 */
export const PRESET_BADGES = ["veryeasy", "easy", "medium", "hard", "veryhard"] as const;

export interface RunCustom {
  difficulty?: Difficulty;
  mutation_frequency?: number;
  blessing_frequency?: number;
  victory_credit_reward_multiplier?: number;
  starting_credits?: number;
  item_credit_reward?: number;
  /** 非冒险模式：0–20。 */
  minimum_mutators?: number;
  minimum_blessings?: number;
  /** 冒险模式：0–5。 */
  mutation_quality?: number;
  blessing_quality?: number;
  /** 冒险模式各层基础因子/祝福：0–20。 */
  act_mutations_1?: number;
  act_mutations_2?: number;
  act_mutations_3?: number;
  act_mutations_4?: number;
  act_blessings_1?: number;
  act_blessings_2?: number;
  act_blessings_3?: number;
  act_blessings_4?: number;
  developer_mode?: boolean;
  developer_events_enabled?: boolean;
  developer_skip_battles?: boolean;
  developer_free_select?: boolean;
}

/** generate.py 的 request：version 恒为 1，其余字段同名同义。 */
export interface RunRequest {
  version: 1;
  mode: Mode;
  preset: number;
  custom: RunCustom | null;
  /** generate.py 里按字符串收，再由生成端 int(seed)。 */
  seed: string | null;
  races: Race[];
  commander: Commander | null;
  choices: number;
  player: string;
  name: string;
  /** 六档之一（slay_launcher.py:432 校验）；落到 run.json.game_speed。 */
  game_speed: GameSpeed;
  /** 0–3（slay_launcher.py:442）；落到 run.json.extra_shop_slots。 */
  extra_shop_slots: number;
  /** 落到 run.json.start_with_spear；带指挥官时生成端强制关（slay_launcher.py:421）。 */
  start_with_spear: boolean;
  /** 落到 run.json.start_with_kerrigan；同上。 */
  start_with_kerrigan: boolean;
  /** Kivy 的「固定三族工人祝福」（multi_class）；落到 run.json.always_multi_class，同上被指挥官强制关。 */
  always_multi_class: boolean;
  /** 标准/冒险才有意义（slay_launcher.py:539）；无尽传 null，由生成端按模式定。 */
  fog_of_war: boolean | null;
}

/** 表单草稿：数值一律按文本保存，提交时再由 requestFromDraft 解析（与 Kivy 的 TextInput 一致）。 */
export interface SetupDraft {
  mode: Mode;
  preset: number;
  custom: boolean;
  customDifficulty: Difficulty;
  mutation: string;
  blessing: string;
  victory: string;
  credits: string;
  itemCredit: string;
  minMutators: string;
  minBlessings: string;
  /** 冒险模式的逐层参数（DifficultyStep）：0-5 的品质与 0-20 的各层数量，只在 custom 时提交（generate.py:82-88）。 */
  mutationQuality: string;
  blessingQuality: string;
  actMutations1: string;
  actMutations2: string;
  actMutations3: string;
  actMutations4: string;
  actBlessings1: string;
  actBlessings2: string;
  actBlessings3: string;
  actBlessings4: string;
  player: string;
  saveName: string;
  seed: string;
  races: Race[];
  commander: Commander;
  commanderMode: boolean;
  /** 标准模式楼层数量。TODO(protocol): generate.py 的 request 没有这个字段（生成端固定 30/12）。 */
  length: string;
  /** 无尽模式每层关卡数量 → choices。 */
  choices: string;
  /** 额外设置（slay_launcher.py:1341-1496）：游戏速度、扩展商店栏位、开局特权与战争迷雾。 */
  gameSpeed: GameSpeed;
  extraShopSlots: string;
  startWithSpear: boolean;
  startWithKerrigan: boolean;
  alwaysMultiClass: boolean;
  fogOfWar: boolean;
  /** 开发者选项（DeveloperStep）：只落 custom 分支，键名见 actions/settings.py（generate.py:73-76）。 */
  developerMode: boolean;
  developerEvents: boolean;
  developerSkipBattles: boolean;
  developerFreeSelect: boolean;
}

/** 标准模式楼层上限：Kivy 用 standard_max_layers(races) 按 AP 任务数算，前端拿不到。
 *  TODO(protocol): 需要后端补 standard_max_layers（随种族变化），暂取滑块初值 31。 */
export const MAX_LAYERS = 31;
export const MIN_LAYERS = 2;

export const DEFAULT_DRAFT: SetupDraft = {
  mode: "adventure",
  preset: 2,
  custom: false,
  customDifficulty: PRESETS[2].difficulty,
  mutation: PRESETS[2].mutation_frequency.toFixed(2),
  blessing: PRESETS[2].blessing_frequency.toFixed(2),
  victory: PRESETS[2].victory_credit_reward_multiplier.toFixed(2),
  credits: String(PRESETS[2].starting_credits),
  itemCredit: String(PRESETS[2].item_credit_reward),
  minMutators: "0",
  minBlessings: "0",
  // 逐层参数默认值：机制表:27 的 1/2/3/7 与 1/0/0/0（同 DifficultyStep 的 TUNING_DEFAULTS）。
  mutationQuality: "0",
  blessingQuality: "0",
  actMutations1: "1",
  actMutations2: "2",
  actMutations3: "3",
  actMutations4: "7",
  actBlessings1: "1",
  actBlessings2: "0",
  actBlessings3: "0",
  actBlessings4: "0",
  player: "Player",
  saveName: "",
  seed: "",
  races: ["terran", "zerg", "protoss"],
  commander: "raynor",
  commanderMode: true,
  length: "12",
  choices: "4",
  gameSpeed: "faster",
  extraShopSlots: "0",
  startWithSpear: false,
  startWithKerrigan: false,
  alwaysMultiClass: false,
  fogOfWar: false,
  developerMode: false,
  developerEvents: false,
  developerSkipBattles: false,
  developerFreeSelect: false,
};
