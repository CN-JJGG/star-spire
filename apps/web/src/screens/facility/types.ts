import type { Action } from "../../protocol/actions";
import type {
  ArtanisFacilityFrame,
  DehakaFacilityFrame,
  KerriganFacilityFrame,
  MengskFacilityFrame,
  RaynorFacilityFrame,
  StukovFacilityFrame,
} from "../../protocol/frames";

/**
 * 设施屏的类型：帧取自 protocol/frames.ts 的判别联合（按 commander 分六个成员），
 * 本文件只留「屏幕自己的东西」—— 页签状态、页签入参。
 * 每个指挥官页收到的 `frame` 已经是它自己那个成员（stukov 页拿到的就是 StukovFacilityFrame）。
 */
export type QuoteRow = DehakaFacilityFrame["services"][number];

/** 六个成员共同的外壳（facility.py:98 + session.py:546/566）—— 头部条与分派只看得到这些。 */
export type FacilityShellFrame =
  | DehakaFacilityFrame
  | RaynorFacilityFrame
  | MengskFacilityFrame
  | StukovFacilityFrame
  | KerriganFacilityFrame
  | ArtanisFacilityFrame;

/** slay_raynor_bounty.py:156-170 _make_bounty() 的一条 */
export interface BountyRow {
  contact?: string; portrait?: string; trust?: number;
  id: string;
  tier: number;
  title: string;
  description: string;
  reward: { kind: string; label: string; credits: number; quality?: number };
  penalty: number;
  cancel_fee: number;
  /** 只在 active 里的条目上出现过（accepted_cycle 是后端内部的，界面不读） */
  penalties_paid?: number;
}

/** slay_raynor_bounty.py:441-456 snapshot() */
export interface BountyBoard {
  maxActive: number;
  refreshCost: number;
  canRefresh: boolean;
  active: BountyRow[];
  board: BountyRow[];
  history: string[];
}

/**
 * 设施页的页签状态 —— Facility.cs:239 raynorBountyTab / :376 cultureTab（源码里是 BridgeWindow 的实例字段）
 */
export interface FacilityTabState {
  bounty: boolean;
}

/**
 * 每个指挥官页的入参：设施屏（index.tsx）画外壳与横幅，页只画内容。
 * 主题色由 ui/commander 的 CommanderScreen 注入，页里不传 accent / prefix。
 */
export interface FacilityPageProps<T> {
  frame: T;
  running: boolean;
  send: (action: Action) => void;
  tabs: FacilityTabState;
  onTabs: (next: FacilityTabState) => void;
}

export type DehakaProps = FacilityPageProps<DehakaFacilityFrame>;
export type RaynorProps = FacilityPageProps<RaynorFacilityFrame>;
export type MengskProps = FacilityPageProps<MengskFacilityFrame>;
export type StukovProps = FacilityPageProps<StukovFacilityFrame>;
export type KerriganProps = FacilityPageProps<KerriganFacilityFrame>;
export type ArtanisProps = FacilityPageProps<ArtanisFacilityFrame>;
