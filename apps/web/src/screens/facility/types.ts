import type { Action } from "../../protocol/actions";
import type { ArtanisFacilityFrame, DehakaFacilityFrame, KerriganFacilityFrame, MengskFacilityFrame, RaynorFacilityFrame, StukovFacilityFrame } from "../../protocol/frames";

/**
 * 设施屏的类型：帧一律用 protocol/frames.ts 的判别联合（按 commander 分六个成员），
 * 本文件只留「屏幕自己的东西」—— 页签状态、页签入参。
 * 每个指挥官页收到的 `frame` 已经是它自己那个成员（stukov 页拿到的就是 StukovFacilityFrame）。
 */
export type QuoteRow = DehakaFacilityFrame["services"][number];

/** 六个成员共同的外壳（facility.py:98 + session.py:546/566）—— 头部条与分派只看得到这些。 */
export type FacilityShellFrame = DehakaFacilityFrame | RaynorFacilityFrame | MengskFacilityFrame
  | StukovFacilityFrame | KerriganFacilityFrame | ArtanisFacilityFrame;

/** slay_raynor_bounty.py:156-170 _make_bounty() 的一条 */
export interface BountyRow {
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

/** slay_raynor_bounty.py:177-180 / :359 —— 悬赏条目自带的 field 是文字，整体随面板走同一套游标形状 */
export interface BountyView extends BountyBoard {
  credits: number;
  creditFloor: number;
}

/**
 * 设施页的页签状态 —— Facility.cs:239 raynorBountyTab / :376 cultureTab（源码里是 BridgeWindow 的实例字段）
 */
export interface FacilityTabState {
  bounty: boolean;
  culture: boolean;
}

/** 页与页共用的入参：tabs / send 这些跨指挥官一样的部分。 */
interface FacilityShellProps<T> {
  frame: T;
  accent: string;
  prefix: string;
  running: boolean;
  send: (action: Action) => void;
  tabs: FacilityTabState;
  onTabs: (next: FacilityTabState) => void;
}

/** 每个指挥官页的入参（index.tsx 按 commander 分派，各自只拿到自己那个成员）。 */
export interface DehakaProps extends FacilityShellProps<DehakaFacilityFrame> {}
export interface RaynorProps extends FacilityShellProps<RaynorFacilityFrame> {}
export interface MengskProps extends FacilityShellProps<MengskFacilityFrame> {}
export interface StukovProps extends FacilityShellProps<StukovFacilityFrame> {}
export interface KerriganProps extends FacilityShellProps<KerriganFacilityFrame> {}
export interface ArtanisProps extends FacilityShellProps<ArtanisFacilityFrame> {}

/** 还没有自己页的指挥官（雷诺分支充当兜底）—— 只允许三个已知成员。 */
export type AnyFacilityFrame =
  | RaynorFacilityFrame | MengskFacilityFrame | StukovFacilityFrame | KerriganFacilityFrame | ArtanisFacilityFrame;

