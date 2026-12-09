/**
 * 左翼「孢子囊」—— PrimalChamber.xaml:151-162 + PrimalChamber.xaml.cs:198-262 DrawRoster。
 * 每个单位是一颗挂在血管上的孢子囊；选中的那一颗被膜点亮。
 * 分组顺序照行 201 的 GroupBy 保序：按首次出现的顺序输出。
 */
import { Tooltip } from "@fluentui/react-components";
import { AssetImage } from "../../ui";
import { Button, Chip } from "../../ui/commander";
import { assetPath } from "./bits";
import type { Unit } from "./types";

/** 行 202 —— 分组：建筑 / 首领 / 兵种（首领含 AP_DH_DehakaCoop）。 */
function groupOf(u: Unit): string {
  if (u.kind === "building") return "建筑";
  if (u.kind === "leader" || u.id === "AP_DH_DehakaCoop") return "首领";
  return "兵种";
}

function Pod({ unit, active, onSelect }: { unit: Unit; active: boolean; onSelect: () => void }) {
  const filled = unit.slots.filter((sl) => sl.module !== "").length;
  const genes = unit.genes.length;
  const tip = unit.unlocked
    ? `${unit.name}：已装配 ${filled}/${unit.slots.length} 器官，${genes} 条基因`
    : "尚未解锁，仅支持 3D 预览";
  return (
    <Tooltip content={tip} relationship="description">
      <button
        type="button"
        className="pm-pod"
        aria-label={unit.name}
        aria-current={active ? "true" : undefined}
        data-locked={unit.unlocked ? "false" : "true"}
        onClick={onSelect}
      >
        <span className="pm-pod-icon">
          <AssetImage
            path={assetPath(unit.icon)}
            width={28}
            height={28}
            fit="contain"
            style={{ opacity: unit.unlocked ? 1 : 0.45 }}
          />
          {/* 行 225-226 —— 未解锁时右下角挂锁 14×14 */}
          {!unit.unlocked ? (
            <span style={{ position: "absolute", right: 0, bottom: 0 }}>
              <AssetImage path="theme/Blizzard/Primal/icon_lock_hots.png" width={14} height={14} fit="contain" />
            </span>
          ) : null}
        </span>
        <span className="pm-pod-text">
          <span className="pm-pod-name">{unit.name}</span>
          <span className="pm-pod-sub">
            {unit.unlocked ? `器官 ${filled}/${unit.slots.length} · 基因 ${genes}` : "未解锁 · 点击预览"}
          </span>
        </span>
      </button>
    </Tooltip>
  );
}

export function Roster({
  units,
  unitId,
  onlyUnlocked,
  onToggleFilter,
  onSelect,
}: {
  units: Unit[];
  unitId: string;
  onlyUnlocked: boolean;
  onToggleFilter: () => void;
  onSelect: (id: string) => void;
}) {
  const groups: { key: string; items: Unit[] }[] = [];
  for (const u of units) {
    if (onlyUnlocked && !u.unlocked) continue;
    const key = groupOf(u);
    const g = groups.find((x) => x.key === key);
    if (g) g.items.push(u);
    else groups.push({ key, items: [u] });
  }
  return (
    <>
      {/* 泽鲁斯：德哈卡的母星（真实美术） */}
      <div className="pm-world">
        <AssetImage path="assets/planets/planetviewzerusgrass_diff.png" fit="cover" className="pm-world-img" />
        <span className="pm-world-name">泽鲁斯</span>
      </div>
      <div className="pm-pods-head">
        <Chip tone="accent">原始种群</Chip>
        <span style={{ marginLeft: "auto" }}>
          <Button size="sm" variant="ghost" onClick={onToggleFilter}>
            {onlyUnlocked ? "已解锁" : "全部"}
          </Button>
        </span>
      </div>
      <div className="pm-pods-list">
        {groups.map((g) => (
          <div key={g.key}>
            <div className="pm-pod-group">{g.key}</div>
            {g.items.map((u) => (
              <Pod key={u.id} unit={u} active={u.id === unitId} onSelect={() => onSelect(u.id)} />
            ))}
          </div>
        ))}
      </div>
    </>
  );
}
