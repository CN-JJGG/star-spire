import type { ChoiceOption, ChoicesFrame } from "../../protocol/events";

/**
 * 故事屏用到的帧字段。协议里 briefing 只标成 Record<string, unknown>，
 * 这里按 session.py 的 emit 参数与 fixtures/*.json 收窄，不猜字段。
 */

/** 本关因子 / 祝福（BattleUI/effects.py battle_rows：blessing 为真的是祝福）。 */
export interface BriefingFactor {
  name: string;
  description?: string;
  icon?: string;
  status?: string;
  blessing?: boolean;
  severity?: number;
}

export interface BriefingEquipment {
  name: string;
  description?: string;
  icon?: string;
  /** 遗物 / 物资前缀（slay_adventure_gear.py:11 的 relic:: / potion::，Kivy 按它分两组）。 */
  kind?: string;
  status?: string;
  count?: number;
}

export interface BriefingEvent {
  name: string;
  description?: string;
  status?: string;
}

/** 检查点奖励行：slay_mission_briefing.checkpoint_rows 的字段（:46-47）。 */
export interface Checkpoint {
  id?: number;
  objective: string;
  reward?: string;
  checked?: boolean;
  /** LocationType 名（VICTORY / VICTORY_CACHE / CHALLENGE …）。 */
  type?: string;
}

/** 军费拆解，来自 slay_mission_briefing.mission_model 的 credits（:90）。 */
export interface CreditBreakdown {
  base: number;
  severity: number;
  factor: number;
  adjustment: number;
}

export interface BriefingFrame {
  mission: number;
  title: string;
  english?: string;
  /** info.mission_name（session.py 的 show_briefing），planet_source 的查表键。 */
  world?: string;
  preview?: boolean;
  canSkip?: boolean;
  floorToken?: number;
  race?: string;
  sector?: string;
  floor?: number;
  difficulty?: string;
  kind?: string;
  reward?: number;
  credits?: CreditBreakdown;
  factors?: BriefingFactor[];
  equipment?: BriefingEquipment[];
  events?: BriefingEvent[];
  checkpoints?: Checkpoint[][];
  /** 战役简介正文（session.py 的 show_briefing：briefingText=tr(ap.BRIEFING_TEXT)）。 */
  briefingText?: string;
}

/**
 * 战斗胜利奖励帧（rewards.py RewardQueue.snapshot 挂在 choices 事件上，command="reward"）。
 * options 就是「choices 选项 + rewards.card_fields()」：徽章走 ChoiceOption.badge。
 * card_fields 不发 available（奖励项恒可领），帧里带了才用 —— 不要拿它禁用「领取」。
 */
export interface RewardOption extends Omit<ChoiceOption, "available"> {
  available?: boolean;
  icon?: string;
  /** card_fields：slay_item_quality.grade 的品质档（0–8）。 */
  quality?: number;
  rarity?: string;
  color?: string;
  group?: string;
}

export interface RewardDrop {
  id: string;
  title: string;
  kind?: string;
}

export interface RewardFrame {
  mission: number;
  title: string;
  command?: string;
  options: RewardOption[];
  refresh?: { id: string; count: number };
  drops?: RewardDrop[];
}

/** gift / event / outcome 帧在协议之外多带的现场字段（session.py 的 emit 参数）。 */
export interface SceneFrame extends ChoicesFrame {
  command?: string;
  options: (ChoiceOption & { icon?: string; badge?: string })[];
}

export function isReward(frame: ChoicesFrame | null): boolean {
  return (frame as SceneFrame | null)?.command === "reward";
}
