/**
 * primal 屏的形状。帧与快照一律在 protocol/frames.ts；这里只留屏幕自己的东西。
 * 字段一律照协议真源抄，不猜：
 *   - 快照：基线源代码/Archipelago/primal_chamber.py:125-126 Snapshot
 *   - 单位与模块字段：同文件 snapshot() 里的 dict(...) 键
 */

/** primal_edit 的附加字段（primal_chamber.py:33-35 的 cmd.get(...) 键）。 */
export interface EditArgs {
  module?: string;
  slot?: string;
  index?: number;
  target?: number;
  expr?: string;
  targetSlot?: string;
}

/** PrimalChamber.xaml.cs:330 —— DragModule(Module, Slot, Gene)。 */
export interface DragCycle {
  module: string;
  slot: string | null;
  gene: number;
}

/** 拖拽载荷的 MIME（PrimalChamber.xaml.cs:340 的 DataObject(typeof(DragModule))）。 */
export const CYCLE_MIME = "application/x-primal-cycle";

/** PrimalChamber.xaml.cs:18 tab 只有三页。 */
export type Tab = "organ" | "gene" | "market";

export type {
  EventDetailFrame as DetailFrame,
  FacilityFrame,
  PrimalErrorFrame,
  PrimalFrame,
  PrimalGene as GeneEntry,
  PrimalModule as Module,
  PrimalSlot as Slot,
  PrimalUnit as Unit,
} from "../../protocol/frames";

