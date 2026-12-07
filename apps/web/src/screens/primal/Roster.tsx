/**
 * 左栏「原始种群」—— PrimalChamber.xaml:151-162 + PrimalChamber.xaml.cs:198-262 DrawRoster。
 */
import { Button, makeStyles, Tooltip } from "@fluentui/react-components";
import { useState } from "react";
import { AssetImage, CommandSkin } from "../../ui";
import { ACCENT, JADE, QUIET, assetPath } from "./bits";
import type { Unit } from "./types";

/** 行 202 —— 分组：建筑 / 首领 / 兵种（首领含 AP_DH_DehakaCoop）。 */
function groupOf(u: Unit): string {
  if (u.kind === "building") return "建筑";
  if (u.kind === "leader" || u.id === "AP_DH_DehakaCoop") return "首领";
  return "兵种";
}

const useStyles = makeStyles({
  /** 行 255 —— Button Padding 0 · Margin 0,1,2,3 · MinHeight 0 · Cursor Hand */
  card: {
    position: "relative",
    display: "block",
    width: "100%",
    minHeight: 0,
    margin: "1px 2px 3px 0",
    padding: 0,
    border: "none",
    borderRadius: 0,
    background: "transparent",
    cursor: "pointer",
    justifyContent: "flex-start",
    textAlign: "left",
  },
  /** 行 221 —— DockPanel Margin 6,5,6,5 */
  body: { position: "relative", display: "flex", alignItems: "center", margin: "5px 6px" },
  name: { fontSize: "12.8px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  /** 行 234 —— FontSize 10.5 · Opacity .85 */
  summary: { fontSize: "10.5px", opacity: 0.85 },
});

function RosterCard({ unit, active, onSelect }: { unit: Unit; active: boolean; onSelect: () => void }) {
  const s = useStyles();
  const [hover, setHover] = useState(false);
  const filled = unit.slots.filter((sl) => sl.module !== "").length;
  const genes = unit.genes.length;
  const tip = unit.unlocked
    ? `${unit.name}：已装配 ${filled}/${unit.slots.length} 器官，${genes} 条基因`
    : "尚未解锁，仅支持 3D 预览";
  return (
    <Tooltip content={tip} relationship="description">
      <Button
        appearance="transparent"
        aria-label={unit.name}
        className={s.card}
        onClick={onSelect}
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
      >
        <CommandSkin state={active ? "primal-card-selected" : hover ? "primal-card-hover" : "primal-card"} />
        <span className={s.body}>
          <span style={{ position: "relative", width: "30px", height: "30px", marginRight: "8px", flexShrink: 0 }}>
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
          <span style={{ position: "relative", minWidth: 0, display: "flex", flexDirection: "column" }}>
            <span
              className={s.name}
              style={{
                fontWeight: active ? 700 : 400,
                color: active ? ACCENT : unit.unlocked ? "#ffffff" : QUIET,
              }}
            >
              {unit.name}
            </span>
            <span className={s.summary} style={{ color: unit.unlocked ? JADE : QUIET }}>
              {unit.unlocked ? `器官 ${filled}/${unit.slots.length} · 基因 ${genes}` : "未解锁 · 点击预览"}
            </span>
          </span>
        </span>
      </Button>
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
  // 行 201 —— GroupBy 保序：按首次出现的顺序输出分组
  const groups: { key: string; items: Unit[] }[] = [];
  for (const u of units) {
    if (onlyUnlocked && !u.unlocked) continue;
    const key = groupOf(u);
    const g = groups.find((x) => x.key === key);
    if (g) g.items.push(u);
    else groups.push({ key, items: [u] });
  }
  return (
    <div style={{ position: "relative", display: "flex", flexDirection: "column", minHeight: 0, margin: "0 8px 0 0" }}>
      <CommandSkin state="primal-panel" />
      <div style={{ position: "relative", display: "flex", flexDirection: "column", minHeight: 0, margin: "8px 10px 10px", flex: 1 }}>
        <div style={{ display: "flex", alignItems: "center", margin: "2px 2px 6px" }}>
          {/* 行 155 —— FontSize 14.5 SemiBold · Mint */}
          <span style={{ fontSize: "14.5px", fontWeight: 600, color: ACCENT }}>原始种群</span>
          {/* 行 157 —— MinHeight 22 · Padding 7,2 · FontSize 11 */}
          <div style={{ marginLeft: "auto" }}>
            <Button
              appearance="transparent"
              onClick={onToggleFilter}
              style={{
                minHeight: "22px",
                minWidth: 0,
                padding: "2px 7px",
                margin: 0,
                fontSize: "11px",
                border: "1px solid #3e5e4b",
                borderRadius: "3px",
                color: "#e3efe4",
              }}
            >
              {onlyUnlocked ? "已解锁" : "全部"}
            </Button>
          </div>
        </div>
        <div style={{ flex: 1, minHeight: 0, overflowY: "auto", overflowX: "hidden" }}>
          {groups.map((g) => (
            <div key={g.key}>
              {/* 行 203-204 —— 分组头 11.5 · Mint · Margin 2,6,4,3 */}
              <div style={{ margin: "6px 4px 3px 2px", fontSize: "11.5px", color: ACCENT }}>{g.key}</div>
              {g.items.map((u) => (
                <RosterCard key={u.id} unit={u} active={u.id === unitId} onSelect={() => onSelect(u.id)} />
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
