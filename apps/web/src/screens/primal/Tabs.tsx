/**
 * 页签行 —— PrimalChamber.xaml:137-147。
 * 三枚页签走共用 Tabs；窄窗多一枚「查看模型」与单位下拉（PrimalChamber.xaml.cs:298-300 / xaml:139）。
 */
import { Button, Tabs as KitTabs } from "../../ui/commander";
import { UnitSelect } from "./bits";
import type { Tab, Unit } from "./types";

const ITEMS = [
  { key: "organ", label: "器官装配" },
  { key: "gene", label: "基因编排" },
  { key: "market", label: "德哈卡科技" },
];

export function Tabs({
  tab,
  onTab,
  units,
  unitId,
  onUnit,
  wide,
  compact,
  focusModel,
  onToggleSpecimen,
}: {
  tab: Tab;
  onTab: (t: Tab) => void;
  units: Unit[];
  unitId: string;
  onUnit: (id: string) => void;
  wide: boolean;
  compact: boolean;
  focusModel: boolean;
  onToggleSpecimen: () => void;
}) {
  const market = tab === "market";
  return (
    <div className="pm-topbar">
      <KitTabs ariaLabel="原始进化腔" items={ITEMS} value={tab} onChange={(key) => onTab(key as Tab)} />
      {/* 行 144 —— 窄窗才出现的「查看模型 / 返回装配」 */}
      {compact && !market ? (
        <Button size="sm" onClick={onToggleSpecimen}>
          {focusModel ? "返回装配" : "查看模型"}
        </Button>
      ) : null}
      {!wide && !market ? <UnitSelect units={units} unitId={unitId} onUnit={onUnit} /> : null}
    </div>
  );
}
