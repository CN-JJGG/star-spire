import { LAYER_COUNT, COMING_SOON_LABEL, isChainLocked, isComingSoon, isPreviewOnly, lockHint, MODES, OFFICERS, raceOf, type Preset } from "./data";
import type { CustomPreset, DifficultyMode } from "../../protocol/difficulties";
export type { CustomPreset } from "../../protocol/difficulties";

/**
 * 旅程设置 —— 照 JourneySetup.cs:51-57 的 SetupRequest 与 CustomDifficulty.cs 的预设结构。
 * 字段名一律照 generation_options()（Archipelago/generate.py:13-74）读的键，不另起名。
 */
export type ModeId = DifficultyMode;

export const DIFFICULTIES = ["easy", "medium", "hard", "brutal"] as const;

/**
 * 右上角与后端共用的名字：填了玩家名就用玩家名，留空则用当前指挥官的名字。
 * 开始游戏时同一份结果随 SetupRequest 的 player 交给后端（app.py:104 的 player_name）。
 */
export const playerName = (player: string, commander: string | undefined) =>
  player.trim() || OFFICERS.find((o) => o.Id === commander)?.Name || "Player";

/** CustomDifficulty.cs:34 —— 四档战斗难度的中文名。 */
export const difficultyLabel = (key: string) =>
  key === "easy" ? "简单" : key === "medium" ? "普通" : key === "hard" ? "困难" : "残酷";

/** 旧预设没写 Mode 时，按冒险专属字段识别。 */
export const presetMode = (p: CustomPreset): ModeId =>
  p.Mode ?? (Object.keys(p.Data).some((k) => k.startsWith("act_") || k === "mutation_quality" || k === "blessing_quality") ? "expedition" : "adventure");

/** CustomDifficulty.cs:14-22 —— 难度浮窗右侧的摘要。 */
export function difficultySummary(data: Record<string, unknown>, expedition: boolean): string {
  const rows = [`战斗难度　${difficultyLabel(String(data.difficulty ?? ""))}`];
  if (!expedition) {
    rows.push(`因子倍率　×${data.mutation_frequency}`, `祝福倍率　×${data.blessing_frequency}`);
  }
  rows.push(
    `胜利军费　×${data.victory_credit_reward_multiplier}`,
    `每关科技抽取奖励上限　${data.tech_draw_limit}`,
    `初始军费　${data.starting_credits}`,
    `检查点军费　${data.item_credit_reward}`,
  );
  rows.push("科技价格　" + [1, 2, 3, 4, 5].map((i) => data["tech_price_" + i]).join(" / "));
  return rows.join("\n");
}

/** CustomDifficulty.cs:15-20 —— 内置档的摘要（因子/祝福倍率按当前模式决定是否出现）。 */
export const builtinSummary = (p: Preset, mode: ModeId) => difficultySummary({ ...p }, mode === "expedition");

/** CustomDifficulty.cs:28-32 —— 自定义档 = 内置档打底再覆盖 Data。 */
export const customSummary = (p: CustomPreset, defaults: Preset[], mode: ModeId) =>
  difficultySummary({ ...defaults[p.Index], ...p.Data }, mode === "expedition");

/** CustomDifficulty.cs:63 —— 编辑浮窗读的是「内置档打底 + 这条的覆盖」。 */
/** 难度列表里选中项的下标：前 defaults.length 个是内置档，之后是当前模式的自定义档。 */
export interface DifficultyEntry {
  name: string;
  summary: string;
  /** 内置档的 PRESETS 下标；自定义档指向它继承的那一档。 */
  index: number;
  preset?: Preset;
  custom?: CustomPreset;
}

export interface DifficultySelection {
  index: number;
  name?: string;
}

export function selectedDifficulty(entries: DifficultyEntry[], selection?: DifficultySelection): number {
  const custom = selection?.name ? entries.findIndex((entry) => entry.custom?.Name === selection.name) : -1;
  if (custom >= 0) return custom;
  const standard = entries.findIndex((entry) => !entry.custom && entry.index === (selection?.index ?? 2));
  return Math.max(0, standard);
}

export function difficultyList(defaults: Preset[], customs: CustomPreset[], mode: ModeId): DifficultyEntry[] {
  const visible = customs.filter((p) => presetMode(p) === mode && p.Index >= 0 && p.Index < defaults.length);
  return [
    ...defaults.map((p, i) => ({ name: p.name, summary: builtinSummary(p, mode), index: i, preset: p })),
    ...visible.map((p) => ({ name: p.Name, summary: customSummary(p, defaults, mode), index: p.Index, custom: p })),
  ];
}

export interface JourneyForm {
  name: string;
  seed: string;
  mode: ModeId;
  /** 难度列表下标（内置档 + 自定义档拼在一起）。 */
  preset: number;
  player: string;
  avatar: string | null;
  customs: CustomPreset[];
}

/**
 * JourneySetup.cs:51-57 —— SetupRequest。custom 只在选中自定义档时给（presetIndex < defaults.Length 时 null）。
 */
export function setupRequest(commander: string, form: JourneyForm, defaults: Preset[]) {
  const entry = difficultyList(defaults, form.customs, form.mode)[form.preset] ?? difficultyList(defaults, form.customs, form.mode)[0];
  const race = raceOf(commander);
  return {
    version: 1,
    mode: MODES.find((m) => m.id === form.mode)?.id ?? "adventure",
    preset: entry.index,
    custom: entry.custom ? entry.custom.Data : null,
    commander,
    races: commander === "stukov" ? ["terran", "zerg"] : [race],
    layers: String(LAYER_COUNT),
    choices: "4",
    // 这三个必须是**字符串**：undefined 会被 JSON.stringify 直接丢掉，
    // 于是 generate.py 读 request["player"] 就 KeyError（真实模式"无法启动游戏"的直接原因之一）。
    name: String(form.name ?? "").trim(),
    player: playerName(String(form.player ?? ""), commander),
    avatar: form.avatar ?? commander,
    seed: String(form.seed ?? "").trim(),
  };
}

/** CommanderLobby.cs:65 —— 种子须为非负整数，留空则随机。 */
export const seedValid = (seed: string) => /^[0-9]*$/.test(seed.trim());

/**
 * CommanderLobby.cs:62-67 ValidateLobby + generate.py:36-41 validate_new_commander：
 * 未解锁 / 开发中 / 非法种子 / 未选模式几种情况下不开始。
 */
export function validateLobby(commander: string | undefined, seed: string, ready: boolean, stukovUnlocked = false, abathurUnlocked = false, dehakaUnlocked = false, cleared: readonly string[] = []): string | null {
  if (!ready) return "正在读取旅程预设…";
  if (!commander) return "请选择指挥官。";
  if (isComingSoon(commander, stukovUnlocked, abathurUnlocked, dehakaUnlocked)) return `该指挥官${COMING_SOON_LABEL}。`;
  if (isChainLocked(commander, cleared)) return lockHint(commander, cleared);
  if (isPreviewOnly(commander, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared)) return "此指挥官暂未开放。";
  if (!seedValid(seed)) return "种子须为非负整数，留空则随机。";
  return null;
}

/** JourneySetup.cs:36 —— 列表摘要里的难度名（easy/medium/hard/brutal → 简/普/难/残）。 */
export const sc2Difficulty = (key: string) =>
  key === "easy" ? "简单" : key === "medium" ? "普通" : key === "hard" ? "困难" : key === "brutal" ? "残酷" : key;
