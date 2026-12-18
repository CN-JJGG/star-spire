import { highlightDescription } from "../../ui/textHighlights";
import { CostPill, GAS_ICON, MINERAL_ICON, Pill } from "./bits";
import { Meter } from "../../ui/commander";
import type { PrimalFrame, Unit } from "./types";

export function CorePlate({ state, unit }: { state: PrimalFrame; unit: Unit }) {
  const core = unit.core;
  const traits = core.traits ?? [];
  const capMax = Math.max(1, state.limit); // 行 407-408
  const capUsed = unit.used;
  const hasSpecial = (unit.special_bonuses ?? []).length > 0;
  const hasRecessive = (unit.recessive_bonuses ?? []).length > 0;
  // 行 441 —— 核心卡的 ToolTip：固有特性描述 + 进化潜能条件
  const tipLines: string[] = [];
  for (const t of traits) {
    const name = typeof t === "string" ? t : t.name;
    const desc = typeof t === "string" ? "" : t.description;
    if (desc) tipLines.push(name + "：" + desc);
  }
  for (const t of core.unlockable_traits ?? []) tipLines.push(t.name + "（" + t.requirement + "）");

  return (
    <div className="pm-bone" title={tipLines.length ? tipLines.join("\n") : undefined}>
      <div className="pm-bone-main">
      <div className="pm-bone-head">
        <span className="pm-bone-name">{core.name}</span>
        {/* 行 406-410 —— 单位器官预算徽章 */}
        <span style={{ marginLeft: "auto" }}>
          <Pill
            text={"单位器官 " + capUsed + "/" + capMax}
            color={capUsed >= capMax ? "var(--ck-accent)" : "var(--ck-ok)"}
          />
        </span>
      </div>
      {/* 行 412 —— 描述 */}
      <span className="pm-bone-desc">{highlightDescription(core.description)}</span>

      {/* 行 424-445 —— 特性药丸：固有 / 进化潜能 */}
      {traits.length > 0 || (core.unlockable_traits ?? []).length > 0 ? (
        <div className="pm-bone-traits">
          {traits.map((t, i) => {
            const name = typeof t === "string" ? t : t.name;
            const desc = typeof t === "string" ? "" : t.description;
            return <Pill key={"t" + i} text={"" + name} color="var(--ck-ok)" title={desc || undefined} />;
          })}
          {(core.unlockable_traits ?? []).map((t, i) => (
            <Pill key={"u" + i} text={"" + t.name} color="var(--ck-accent)" title={"进化潜能：" + t.requirement} />
          ))}
        </div>
      ) : null}

      {/* 行 448-458 —— 预算进度条 + 矿物/瓦斯增量 */}
      <div className="pm-bone-bar">
        <Meter value={capUsed} max={capMax} label="单位器官预算" />
        <div className="pm-bone-costs">
          <CostPill icon={MINERAL_ICON} text={"+" + unit.cost.minerals} color="var(--ck-fg)" />
          <CostPill icon={GAS_ICON} text={"+" + unit.cost.gas} color="var(--ck-ok)" />
        </div>
      </div>

      <div className="pm-summary">
        {unit.bonuses || !hasSpecial ? (
          <div className="pm-summary-stats">
            <span className="pm-bone-key">默认加成</span>
            {unit.bonuses ? unit.bonuses.split(/[·・]/).map((part,i) => (
              <span key={i} className="pm-summary-stat">{part.trim()}</span>
            )) : <span>装配器官或显性基因后生效</span>}
          </div>
        ) : null}
        {hasSpecial && <EffectList effects={unit.special_bonuses} />}
        {hasRecessive && <EffectList effects={unit.recessive_bonuses} recessive />}
      </div>
      </div>
    </div>
  );
}

function EffectList({ effects, recessive = false }: {
  effects: Unit["special_bonuses"];
  recessive?: boolean;
}) {
  const groups = new Map<string, { name: string; text: string; count: number }>();
  for (const { name, text } of effects) {
    const key = JSON.stringify([name, text]);
    const group = groups.get(key);
    if (group) group.count++;
    else groups.set(key, { name, text, count: 1 });
  }
  return (
    <section className={recessive ? "pm-effects is-recessive" : "pm-effects"}>
      <h4>{recessive ? "隐性基因" : "已生效特性"}
        {recessive && <small>原始决斗后有概率激发</small>}
      </h4>
      <ul>
        {Array.from(groups, ([key, { name, text, count }]) => (
          <li key={key}>
            <strong>{name}{count > 1 && <span title="相同效果的条目数">×{count}</span>}</strong>
            <span>{text}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
