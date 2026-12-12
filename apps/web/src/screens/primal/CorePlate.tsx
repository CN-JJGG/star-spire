import { highlightDescription } from "../../ui/textHighlights";
/**
 * 核心谱系 —— PrimalChamber.xaml.cs:392-535 DrawEditor 的核心卡。
 * 贴在培养囊下面的一块骨板：这一屏的「标本是谁、还剩多少器官预算、加成是什么」都在这里。
 */
import { CostPill, GAS_ICON, MINERAL_ICON, Pill } from "./bits";
import { CommanderArt, Meter } from "../../ui/commander";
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
      <CommanderArt id="dehaka" height={230} className="pm-bone-art" stillOnly />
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

      {/* 行 424-445 —— 特性药丸：◆ 固有 / ✧ 进化潜能 */}
      {traits.length > 0 || (core.unlockable_traits ?? []).length > 0 ? (
        <div className="pm-bone-traits">
          {traits.map((t, i) => {
            const name = typeof t === "string" ? t : t.name;
            const desc = typeof t === "string" ? "" : t.description;
            return <Pill key={"t" + i} text={"◆ " + name} color="var(--ck-ok)" title={desc || undefined} />;
          })}
          {(core.unlockable_traits ?? []).map((t, i) => (
            <Pill key={"u" + i} text={"✧ " + t.name} color="var(--ck-accent)" title={"进化潜能：" + t.requirement} />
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

      {/* 行 465-511 —— 默认加成 / 特殊加成 / 隐性基因 */}
      <div style={{ marginTop: 6 }}>
        <span className="pm-bone-key">默认加成　</span>
        {unit.bonuses ? (
          <span className="pm-bone-bonus" style={{ display: "inline" }}>
            {unit.bonuses}
          </span>
        ) : !hasSpecial ? (
          <span className="pm-bone-bonus" style={{ display: "inline", color: "var(--ck-fg-mute)" }}>
            暂无（装配器官或显性基因后生效）
          </span>
        ) : null}
        {(unit.special_bonuses ?? []).map((sp, i) => (
          <span key={"sp" + i} className="pm-bone-bonus">
            {"◆ " + sp.name + "：" + sp.text}
          </span>
        ))}
        {hasRecessive ? (
          <>
            <span className="pm-bone-key" style={{ display: "block", marginTop: 4, color: "var(--ck-fg-dim)" }}>
              原始决斗后有概率激发（隐性基因）
            </span>
            {(unit.recessive_bonuses ?? []).map((rc, i) => (
              <span key={"rc" + i} className="pm-bone-bonus" style={{ color: "var(--ck-accent)" }}>
                {"✧ " + rc.name + "：" + rc.text}
              </span>
            ))}
          </>
        ) : null}
      </div>
      </div>
    </div>
  );
}
