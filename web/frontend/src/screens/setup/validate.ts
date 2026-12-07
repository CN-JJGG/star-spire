/**
 * 表单 → request，以及校验。校验顺序与文案逐条照抄 generate.py 的 generation_options()，
 * 越界/类型错误的判定照抄 slay_run_options.validate_new_commander 与 generate.py 的 custom 分支。
 * 返回的是 i18n 键，由屏内 t() 渲染（generate.py 只有中文原文，英文为自译，见 docs/i18n.md §9）。
 */
import type { Key } from "../../i18n";
import { load as loadSettings } from "../settings/types";
import { COMMANDERS, DIFFICULTIES, MODES, PREVIEW_COMMANDERS, PRESETS } from "./types";
import type { RunCustom, RunRequest, SetupDraft } from "./types";

const NUMERIC_FIELDS = [
  "mutation_frequency",
  "blessing_frequency",
  "victory_credit_reward_multiplier",
  "starting_credits",
  "item_credit_reward",
] as const;

const DEV_FLAGS = [
  "developer_mode",
  "developer_events_enabled",
  "developer_skip_battles",
  "developer_free_select",
] as const;

const ACT_FIELDS = [
  "act_mutations_1",
  "act_mutations_2",
  "act_mutations_3",
  "act_mutations_4",
  "act_blessings_1",
  "act_blessings_2",
  "act_blessings_3",
  "act_blessings_4",
] as const;

/** 逐层参数：草稿的驼峰键 → generate.py:83 收的 custom 键。 */
const ACT_DRAFT_KEY: Record<(typeof ACT_FIELDS)[number], keyof SetupDraft> = {
  act_mutations_1: "actMutations1",
  act_mutations_2: "actMutations2",
  act_mutations_3: "actMutations3",
  act_mutations_4: "actMutations4",
  act_blessings_1: "actBlessings1",
  act_blessings_2: "actBlessings2",
  act_blessings_3: "actBlessings3",
  act_blessings_4: "actBlessings4",
};

/** 空文本 = 未填，交给 generate.py 回落到预设值。 */
function parse(text: string): number | undefined {
  const trimmed = text.trim();
  return trimmed === "" ? undefined : Number(trimmed);
}

function customFromDraft(d: SetupDraft): RunCustom {
  const custom: RunCustom = { difficulty: d.customDifficulty };
  const mutation = parse(d.mutation);
  if (mutation !== undefined) custom.mutation_frequency = mutation;
  const blessing = parse(d.blessing);
  if (blessing !== undefined) custom.blessing_frequency = blessing;
  const victory = parse(d.victory);
  if (victory !== undefined) custom.victory_credit_reward_multiplier = victory;
  // generate.py 对这两个字段做 int(value)，即向零截断。
  const credits = parse(d.credits);
  if (credits !== undefined) custom.starting_credits = Math.trunc(credits);
  const itemCredit = parse(d.itemCredit);
  if (itemCredit !== undefined) custom.item_credit_reward = Math.trunc(itemCredit);
  const minMutators = parse(d.minMutators);
  if (minMutators !== undefined) custom.minimum_mutators = minMutators;
  const minBlessings = parse(d.minBlessings);
  if (minBlessings !== undefined) custom.minimum_blessings = minBlessings;
  // 冒险模式的逐层参数：generate.py:86 用 isinstance(int) 校验，所以一律向零截断。
  const quality = parse(d.mutationQuality);
  if (quality !== undefined) custom.mutation_quality = Math.trunc(quality);
  const blessingQuality = parse(d.blessingQuality);
  if (blessingQuality !== undefined) custom.blessing_quality = Math.trunc(blessingQuality);
  for (const key of ACT_FIELDS) {
    const value = parse(String(d[ACT_DRAFT_KEY[key]] ?? ""));
    if (value !== undefined) custom[key] = Math.trunc(value);
  }
  // 四个开发者开关：键名照 generate.py:73 与 actions/settings.py。
  custom.developer_mode = d.developerMode;
  custom.developer_events_enabled = d.developerEvents;
  custom.developer_skip_battles = d.developerSkipBattles;
  custom.developer_free_select = d.developerFreeSelect;
  return custom;
}

/** 草稿 → generate.py 的 request。 */
export function requestFromDraft(d: SetupDraft): RunRequest {
  const commander = COMMANDERS.find((c) => c.key === d.commander);
  // Kivy 在「冒险模式 + 指挥官模式」下按指挥官重写种族勾选（slay_launcher.py:1899）。
  const officerRaces = d.mode === "expedition" && d.commanderMode && commander ? commander.races : null;
  // 开发者开关只落 custom 分支（generate.py:73-76）：设置页的开关或 DeveloperStep 的四个开关
  // 任一打开，没勾「自定义难度」也要带 custom，否则后端收不到；全关时仍传 null。
  const settingsDev = loadSettings().developer_mode;
  const stepDev = d.developerMode || d.developerEvents || d.developerSkipBattles || d.developerFreeSelect;
  const custom = d.custom || settingsDev || stepDev
    ? { ...customFromDraft(d), developer_mode: d.developerMode || settingsDev }
    : null;
  return {
    version: 1,
    mode: d.mode,
    preset: d.preset,
    custom,
    seed: d.seed.trim() ? d.seed.trim() : null,
    races: officerRaces ? [...officerRaces] : d.races,
    commander: d.commanderMode ? d.commander : null,
    choices: d.mode === "endless" ? Number(d.choices) : 4,
    player: d.player.trim() || "Player",
    name: d.saveName.trim(),
    // 新控件只会产出合法值（下拉/开关），非法值由 generate.py 的 generation_options 拒绝。
    game_speed: d.gameSpeed,
    extra_shop_slots: Number(d.extraShopSlots),
    start_with_spear: d.startWithSpear,
    start_with_kerrigan: d.startWithKerrigan,
    always_multi_class: d.alwaysMultiClass,
    fog_of_war: d.mode === "endless" ? null : d.fogOfWar,
  };
}

/** 返回第一条报错的词条键；null = 可以提交。文案逐字照抄 generate.py。 */
export function validateRequest(r: RunRequest): Key | null {
  if (r.version !== 1) return "setup.error.version";

  const preset = PRESETS[r.preset];
  if (!MODES.some((m) => m.key === r.mode) || !Number.isInteger(r.preset) || !preset) {
    return "setup.error.mode";
  }

  const custom = r.custom;
  if (custom) {
    if (!custom.difficulty || !DIFFICULTIES.includes(custom.difficulty)) return "setup.error.customDifficulty";
    for (const field of NUMERIC_FIELDS) {
      const value = custom[field] ?? preset[field];
      if (!Number.isFinite(value) || value < 0 || value > 1_000_000) return "setup.error.number";
    }
  }

  if (r.seed && !/^[0-9]+$/.test(r.seed)) return "setup.error.seed";

  const officer = r.mode === "endless" ? null : r.commander;
  if (r.commander && PREVIEW_COMMANDERS.includes(r.commander)) return "setup.error.previewCommander";
  if (!officer && r.races.length === 0) return "setup.error.race";
  const selectable = officer !== null && !PREVIEW_COMMANDERS.includes(officer);
  if (r.mode !== "endless" && !selectable) return "setup.error.commander";
  if (r.mode === "endless" && !(Number.isInteger(r.choices) && r.choices >= 1 && r.choices <= 6)) {
    return "setup.error.choices";
  }

  if (custom) {
    for (const key of DEV_FLAGS) {
      if (custom[key] !== undefined && typeof custom[key] !== "boolean") return "setup.error.devFlags";
    }
    if (r.mode !== "expedition") {
      for (const key of ["minimum_mutators", "minimum_blessings"] as const) {
        const value = custom[key];
        if (value !== undefined && !(Number.isInteger(value) && value >= 0 && value <= 20)) {
          return "setup.error.minimum";
        }
      }
    }
    if (r.mode === "expedition") {
      for (const key of ["mutation_quality", "blessing_quality"] as const) {
        const value = custom[key];
        if (value !== undefined && !(Number.isInteger(value) && value >= 0 && value <= 5)) {
          return "setup.error.actRange";
        }
      }
      for (const key of ACT_FIELDS) {
        const value = custom[key];
        if (value !== undefined && !(Number.isInteger(value) && value >= 0 && value <= 20)) {
          return "setup.error.actRange";
        }
      }
    }
  }

  return null;
}
