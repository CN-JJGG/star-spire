/**
 * 右栏检视器 —— PrimalChamber.xaml.cs:392-818。
 * 三块：核心谱系卡（DrawEditor:392-535）、器官槽位（DrawSlots:537-600）、
 * 双螺旋基因序列（DrawGenes:643-731）、可装配模块列表（DrawInventorySection:733-818）。
 * 每表达 5 格（行 690 的 for (n = 0; n < 5; n++)），格子是 46×46 的 SlotTile。
 */
import { useState } from "react";
import { AssetImage, CommandSkin } from "../../ui";
import {
  ACCENT,
  assetPath,
  ChamberButton,
  CostPill,
  GAS_ICON,
  Heading,
  JADE,
  Line,
  Meter,
  MINERAL_ICON,
  qualityColor,
  qualityLabel,
  QUIET,
  SUPPLY_ICON,
} from "./bits";
import { SlotTile } from "./Tile";
import { CYCLE_MIME, type EditArgs, type Module, type PrimalFrame, type Slot, type Unit } from "./types";

/** 行 477 —— ExprName。 */
function exprName(s: string): string {
  return s === "dominant" ? "显性" : "隐性";
}

export interface GenomeProps {
  state: PrimalFrame;
  unit: Unit;
  tab: "organ" | "gene";
  /** 已校验过的槽位（行 556：不在表里就回落到第一个）。 */
  slotId: string;
  /** 已夹紧的基因下标（行 645-646）。 */
  gene: number;
  /** 已夹紧的表达方式（行 647-648）。 */
  expression: string;
  hoverKey: string;
  onlySpare: boolean;
  editable: boolean;
  onSelectSlot: (id: string) => void;
  onSelectGene: (index: number, expression: string) => void;
  onSetExpression: (e: string) => void;
  onHoverKey: (k: string) => void;
  onToggleOnlySpare: () => void;
  onPreviewHover: (slot: string, index?: number) => void;
  edit: (op: string, args?: EditArgs) => void;
}

export function Genome(props: GenomeProps) {
  const { state, unit, tab } = props;
  const core = unit.core;
  const slots = unit.slots ?? [];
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
    <>
      {/* 行 393-400 —— 核心谱系卡：primal-card + Margin 0,0,0,4 */}
      <div style={{ position: "relative", margin: "0 0 4px" }} title={tipLines.length ? tipLines.join("\n") : undefined}>
        <CommandSkin state="primal-card" />
        <div style={{ position: "relative", padding: "9px 11px" }}>
          <div style={{ display: "flex", alignItems: "center" }}>
            <span style={{ fontSize: "16.5px", fontWeight: 700, color: ACCENT }}>{core.name}</span>
            {/* 行 406-410 —— 单位器官预算徽章 */}
            <span style={{ marginLeft: "auto" }}>
              <Badge text={"单位器官 " + capUsed + "/" + capMax} fg={capUsed >= capMax ? ACCENT : JADE} />
            </span>
          </div>
          {/* 行 412 —— 描述 12.5 · Quiet · Margin 0,3,0,6 */}
          <Line size={12.5} color={QUIET} style={{ margin: "3px 0 6px" }}>
            {core.description}
          </Line>

          {/* 行 424-445 —— 特性药丸：◆ 固有（Jade）/ ✧ 进化潜能（Accent） */}
          {traits.length > 0 || (core.unlockable_traits ?? []).length > 0 ? (
            <div style={{ display: "flex", flexWrap: "wrap", margin: "0 0 4px" }}>
              {traits.map((t, i) => {
                const name = typeof t === "string" ? t : t.name;
                const desc = typeof t === "string" ? "" : t.description;
                return <Badge key={"t" + i} text={"◆ " + name} fg={JADE} title={desc || undefined} />;
              })}
              {(core.unlockable_traits ?? []).map((t, i) => (
                <Badge key={"u" + i} text={"✧ " + t.name} fg={ACCENT} title={"进化潜能：" + t.requirement} />
              ))}
            </div>
          ) : null}

          {/* 行 448-458 —— 预算进度条 + 矿物/瓦斯增量 */}
          <div style={{ display: "flex", alignItems: "center", marginTop: "2px" }}>
            <div style={{ flex: 1, minWidth: 0, marginRight: "10px" }}>
              <Meter value={capUsed} max={capMax} height={5} />
            </div>
            <div style={{ display: "flex", flexShrink: 0 }}>
              <CostPill icon={MINERAL_ICON} text={"+" + unit.cost.minerals} color="#e0ffff" />
              <CostPill icon={GAS_ICON} text={"+" + unit.cost.gas} color={JADE} />
            </div>
          </div>

          {/* 行 465-511 —— 默认加成 / 特殊加成 / 隐性基因 */}
          <div
            style={{
              margin: "7px 0 0",
              padding: "6px 8px",
              background: "rgba(11,21,17,0.45)",
              border: "1px solid #345642",
              borderRadius: "3px",
            }}
          >
            <div style={{ display: "flex", flexWrap: "wrap" }}>
              <span style={{ fontSize: "11.8px", fontWeight: 600, color: JADE, whiteSpace: "pre" }}>默认加成　</span>
              {unit.bonuses ? (
                <span style={{ fontSize: "11.8px", color: "#ffffff" }}>{unit.bonuses}</span>
              ) : !hasSpecial ? (
                <span style={{ fontSize: "11.8px", color: QUIET }}>暂无（装配器官或显性基因后生效）</span>
              ) : null}
            </div>
            {(unit.special_bonuses ?? []).map((sp, i) => (
              <span key={"sp" + i} style={{ display: "block", fontSize: "11.5px", color: "#d2ecdc", marginTop: "2px" }}>
                {"◆ " + sp.name + "：" + sp.text}
              </span>
            ))}
            {hasRecessive ? (
              <>
                <span style={{ display: "block", fontSize: "11.8px", fontWeight: 600, color: "#cea8ff", margin: "6px 0 2px" }}>
                  原始决斗后有概率激发（隐性基因）
                </span>
                {(unit.recessive_bonuses ?? []).map((rc, i) => (
                  <span key={"rc" + i} style={{ display: "block", fontSize: "11.5px", color: ACCENT, marginTop: "1px" }}>
                    {"✧ " + rc.name + "：" + rc.text}
                  </span>
                ))}
              </>
            ) : null}
          </div>
        </div>
      </div>

      {tab === "organ" ? <SlotSection {...props} slots={slots} /> : <GeneSection {...props} />}
    </>
  );
}

/** 行 543-600 —— 器官槽位（体内先、体外后）。 */
function SlotSection({ slots, slotId, expression, editable, hoverKey, onSelectSlot, onHoverKey, onPreviewHover, edit, state, unit, onlySpare, onToggleOnlySpare }: GenomeProps & { slots: Slot[] }) {
  const inventory = state.inventory;
  const groups: { zone: string; items: Slot[] }[] = [];
  for (const sl of slots) {
    const g = groups.find((x) => x.zone === sl.zone);
    if (g) g.items.push(sl);
    else groups.push({ zone: sl.zone, items: [sl] });
  }
  groups.sort((a, b) => (a.zone === "internal" ? 0 : 1) - (b.zone === "internal" ? 0 : 1));

  const active = slots.find((sl) => sl.id === slotId) ?? slots[0];
  const current = active ? active.module : "";
  const quality = current ? inventory[current]?.quality ?? 1 : 0;

  return (
    <>
      <Heading title="器官槽位" />
      {groups.map((g) => (
        <div key={g.zone} style={{ display: "flex", alignItems: "flex-start", margin: "3px 0 5px" }}>
          {/* 行 545-552 —— 区域标签：Width 36 · Margin 0,14,0,0 */}
          <span
            style={{
              width: "36px",
              flexShrink: 0,
              marginTop: "14px",
              fontSize: "12px",
              fontWeight: 600,
              color: g.zone === "internal" ? JADE : ACCENT,
            }}
          >
            {g.zone === "internal" ? "体内" : "体外"}
          </span>
          {/* 行 554 —— 换成 CSS Grid：46px 一格（源码是 WrapPanel，格宽固定 46） */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, 46px)", gap: "0 4px", flex: 1, minWidth: 0 }}>
            {g.items.map((sl) => {
              const key = "slot:" + sl.id;
              const mid = sl.module;
              const mod = mid ? inventory[mid] : undefined;
              return (
                <SlotTile
                  key={sl.id}
                  caption={sl.name}
                  icon={mod ? assetPath(mod.icon) : ""}
                  filled={mid !== ""}
                  selected={sl.id === slotId}
                  quality={mid !== "" ? mod?.quality ?? 1 : 0}
                  hovered={hoverKey === key}
                  tip={
                    mid === ""
                      ? sl.name + " · 空槽（点击选择或拖入器官）"
                      : sl.name + " · " + (mod?.name ?? "") + "（右键卸下 / 拖拽互换）"
                  }
                  drag={mid !== "" && editable ? { module: mid, slot: sl.id, gene: -1 } : null}
                  onActivate={() => onSelectSlot(sl.id)}
                  onHover={(on) => {
                    onHoverKey(on ? key : "");
                    onPreviewHover(on ? sl.id : "", -1);
                  }}
                  onUnload={mid !== "" && editable ? () => edit("organ", { slot: sl.id }) : undefined}
                  onDrop={
                    editable
                      ? (d) => {
                          if (d.gene >= 0) return;
                          if (!d.slot) edit("organ", { module: d.module, slot: sl.id });
                          else if (d.slot !== sl.id) edit("swap", { module: d.module, slot: d.slot, targetSlot: sl.id });
                        }
                      : undefined
                  }
                />
              );
            })}
          </div>
        </div>
      ))}

      {/* 行 565-595 —— 选中槽位的详情卡（左边 3px 品质条） */}
      <div
        style={{
          position: "relative",
          margin: "4px 0 2px",
          padding: "7px 10px",
          background: "rgba(16,30,23,0.55)",
          borderStyle: "solid",
          borderWidth: "3px 1px 1px 1px",
          borderColor: current === "" ? "#405e4b" : qualityColor(quality),
          borderRadius: "3px",
        }}
      >
        <div style={{ display: "flex", alignItems: "flex-start" }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <Line size={14} color={ACCENT}>
              {(active?.name ?? "") + "　/　" + (current === "" ? "等待装配器官" : inventory[current]?.name ?? "")}
            </Line>
            {current !== "" ? (
              <Line size={12.5} color={QUIET}>
                {inventory[current]?.description ?? ""}
              </Line>
            ) : null}
          </div>
          {current !== "" ? (
            <ChamberButton
              disabled={!editable}
              style={{ minHeight: "28px", padding: "3px 10px", flexShrink: 0 }}
              onClick={() => edit("organ", { slot: active?.id ?? "" })}
            >
              卸下
            </ChamberButton>
          ) : null}
        </div>
      </div>

      <InventorySection
        row={unit}
        inventory={inventory}
        tab="organ"
        expression={expression}
        onlySpare={onlySpare}
        editable={editable}
        onToggleOnlySpare={onToggleOnlySpare}
        onEquip={(mid) => edit("organ", { module: mid, slot: active?.id ?? "" })}
        onReplace={null}
      />
    </>
  );
}

/** 行 643-731 —— 双螺旋基因序列：每表达固定 5 格。 */
function GeneSection({ unit, gene, expression, hoverKey, editable, onSelectGene, onSetExpression, onHoverKey, onPreviewHover, edit, state, onlySpare, onToggleOnlySpare }: GenomeProps) {
  const inventory = state.inventory;
  const genes = unit.genes ?? [];
  const allowed = unit.expressions ?? [];
  const geneName = (i: number) => inventory[genes[i]?.module]?.name ?? "";

  return (
    <>
      {gene === -2 ? (
        <>
          <Heading title="核心基因 · 固有" />
          {(unit.core.traits ?? []).map((t, i) => (
            <Line key={"ct" + i} size={13} color={QUIET}>
              {typeof t === "string" ? t : t.name + "　" + t.description}
            </Line>
          ))}
        </>
      ) : null}

      <Heading title={"双螺旋基因序列 (" + genes.length + ")"} />
      <Line size={12.5} color={QUIET}>
        {allowed.length === 2
          ? "显性基因在单位诞生时直接生效；隐性基因需在原始决斗后激发。"
          : allowed[0] === "recessive"
            ? "德哈卡每次升级将从序列中随机激发一条隐性基因。"
            : "此原始物种仅可编排显性基因。"}
      </Line>

      {allowed.map((expr) => {
        const indices = genes.map((g, i) => (g.expression === expr ? i : -1)).filter((i) => i >= 0);
        return (
          <div key={expr} style={{ display: "flex", alignItems: "flex-start", margin: "3px 0" }}>
            {/* 行 665-669 —— 表达标签：Width 46 */}
            <span style={{ width: "46px", flexShrink: 0 }}>
              <span style={{ display: "block", fontSize: "12px", fontWeight: 600, color: expr === "dominant" ? JADE : ACCENT }}>
                {exprName(expr)}
              </span>
              <span style={{ display: "block", fontSize: "10.5px", color: QUIET }}>{indices.length}/5</span>
            </span>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 46px)", gap: "0 4px", flex: 1, minWidth: 0 }}>
              {[0, 1, 2, 3, 4].map((n) => {
                const index = n < indices.length ? indices[n] : -1;
                const mid = index < 0 ? "" : genes[index].module;
                const mod = mid ? inventory[mid] : undefined;
                const name = index < 0 ? "空基因位" : geneName(index);
                const q = index < 0 ? 0 : mod?.quality ?? 1;
                const selected = index >= 0 ? index === gene : gene < 0 && expression === expr && n === indices.length;
                const hkey = index >= 0 ? "gene:" + index : "empty:" + expr + ":" + n;
                return (
                  <SlotTile
                    key={hkey}
                    caption={name}
                    icon={index < 0 ? "" : assetPath(mod?.icon ?? "")}
                    filled={index >= 0}
                    selected={selected}
                    quality={q}
                    hovered={hoverKey === hkey}
                    tip={
                      index < 0
                        ? exprName(expr) + " · 点击切换为此序列装配"
                        : exprName(expr) + " · " + name + "（右键移除 / 拖拽排序）"
                    }
                    drag={index >= 0 && editable ? { module: mid, slot: null, gene: index } : null}
                    onActivate={() => onSelectGene(index, expr)}
                    onHover={(on) => {
                      onHoverKey(on ? hkey : "");
                      if (on) onPreviewHover("", index);
                      else onPreviewHover("", -1);
                    }}
                    onUnload={index >= 0 && editable ? () => edit("remove", { index }) : undefined}
                    onDrop={
                      editable
                        ? (d) => {
                            if (d.gene >= 0 && index >= 0) edit("move", { index: d.gene, target: index });
                            else if (d.gene < 0 && index >= 0) edit("replace", { module: d.module, index });
                            else if (d.gene < 0) edit("append", { module: d.module, expr });
                          }
                        : undefined
                    }
                  />
                );
              })}
            </div>
          </div>
        );
      })}

      {/* 行 690-717 —— 选中基因的工具条 */}
      {genes.length > 0 && gene >= 0 ? (
        <div
          style={{
            position: "relative",
            margin: "5px 0 2px",
            padding: "6px 10px",
            background: "rgba(16,30,23,0.55)",
            borderStyle: "solid",
            borderWidth: "3px 1px 1px 1px",
            borderColor: qualityColor(inventory[genes[gene]?.module]?.quality ?? 1),
            borderRadius: "3px",
          }}
        >
          <Line size={14} color={ACCENT}>
            {geneName(gene) + "　/　" + exprName(genes[gene]?.expression ?? "")}
          </Line>
          <div style={{ display: "flex", flexWrap: "wrap", marginTop: "3px" }}>
            <ChamberButton
              disabled={!editable || gene <= 0}
              onClick={() => edit("move", { index: gene, target: gene - 1 })}
            >
              前移
            </ChamberButton>
            <ChamberButton
              disabled={!editable || gene + 1 >= genes.length}
              onClick={() => edit("move", { index: gene, target: gene + 1 })}
            >
              后移
            </ChamberButton>
            {allowed.length > 1 ? (
              <ChamberButton
                disabled={!editable}
                onClick={() =>
                  edit("expression", {
                    index: gene,
                    expr: genes[gene]?.expression === "dominant" ? "recessive" : "dominant",
                  })
                }
              >
                {"转为" + exprName(genes[gene]?.expression === "dominant" ? "recessive" : "dominant")}
              </ChamberButton>
            ) : null}
            <ChamberButton disabled={!editable} onClick={() => edit("remove", { index: gene })}>
              卸下
            </ChamberButton>
          </div>
        </div>
      ) : null}

      {/* 行 688-696 —— 序列注入 */}
      <div style={{ display: "flex", flexWrap: "wrap", margin: "6px 0 0" }}>
        {allowed.map((expr) => (
          <ChamberButton
            key={expr}
            style={{ color: expression === expr ? ACCENT : undefined }}
            onClick={() => onSetExpression(expr)}
          >
            {exprName(expr) + "序列注入"}
          </ChamberButton>
        ))}
      </div>

      <InventorySection
        row={unit}
        inventory={inventory}
        tab="gene"
        expression={expression}
        onlySpare={onlySpare}
        editable={editable}
        onToggleOnlySpare={onToggleOnlySpare}
        onEquip={(mid) => edit("append", { module: mid, expr: expression })}
        onReplace={gene >= 0 ? (mid) => edit("replace", { module: mid, index: gene }) : null}
      />
    </>
  );
}

/** 行 733-762 —— 可装配模块列表头 + 过滤。 */
function InventorySection({
  row,
  inventory,
  tab,
  expression,
  onlySpare,
  editable,
  onToggleOnlySpare,
  onEquip,
  onReplace,
}: {
  row: Unit;
  inventory: Record<string, Module>;
  tab: "organ" | "gene";
  expression: string;
  onlySpare: boolean;
  editable: boolean;
  onToggleOnlySpare: () => void;
  onEquip: (mid: string) => void;
  onReplace: ((mid: string) => void) | null;
}) {
  const choices = row.choices ?? [];
  const inStock = choices.filter((mid) => (inventory[mid]?.spare ?? 0) > 0).length;
  const list = choices.filter((mid) => !onlySpare || (inventory[mid]?.spare ?? 0) > 0);

  return (
    <>
      <div style={{ display: "flex", alignItems: "center", margin: "10px 0 4px" }}>
        <span style={{ fontSize: "14.5px", fontWeight: 600, color: ACCENT }}>
          {tab === "organ" ? "可装配器官模块" : "可注入基因片段"}
        </span>
        <div style={{ marginLeft: "auto" }}>
          <ChamberButton
            style={{ minHeight: "24px", padding: "2px 8px", fontSize: "11.5px" }}
            onClick={onToggleOnlySpare}
          >
            {onlySpare ? "仅有库存 (" + inStock + ")" : "全部 (" + choices.length + ")"}
          </ChamberButton>
        </div>
      </div>

      {list.length === 0 ? (
        <Line size={12.5} color={QUIET}>
          {choices.length === 0
            ? "背包中暂无与此位置兼容的模块。"
            : "当前有库存的兼容模块为空，可点击右上角切换“全部”。"}
        </Line>
      ) : (
        list.map((mid) => {
          const m = inventory[mid];
          if (!m) return null;
          return (
            <ModuleCard
              key={mid}
              mid={mid}
              m={m}
              tab={tab}
              expression={expression}
              editable={editable}
              hasReplace={onReplace !== null}
              onEquip={onEquip}
              onReplace={onReplace}
            />
          );
        })
      )}
    </>
  );
}

/** 行 764-816 —— 模块卡：左侧品质条 + 图标 + 名称/品质/库存 + 费用 + 装配按钮。 */
function ModuleCard({
  mid,
  m,
  tab,
  expression,
  editable,
  hasReplace,
  onEquip,
  onReplace,
}: {
  mid: string;
  m: Module;
  tab: "organ" | "gene";
  expression: string;
  editable: boolean;
  hasReplace: boolean;
  onEquip: (mid: string) => void;
  onReplace: ((mid: string) => void) | null;
}) {
  const [hover, setHover] = useState(false);
  const q = m.quality ?? 1;
  const qb = qualityColor(q);
  // 行 758-759 —— 隐性序列用 recessiveCost，显性/器官用 dominantCost
  const recessiveFee = tab === "gene" && expression !== "dominant";
  const fee = recessiveFee ? m.recessiveCost : m.dominantCost;
  const dominant = tab === "gene" && expression === "dominant";
  const can = editable && m.spare > 0;

  return (
    <div
      style={{ position: "relative", margin: "4px 0", opacity: m.spare > 0 ? 1 : 0.62 }}
      title={m.details || undefined}
      draggable={m.spare > 0 && editable}
      onDragStart={(e) => {
        if (!(m.spare > 0 && editable)) return;
        e.dataTransfer.setData(CYCLE_MIME, JSON.stringify({ module: mid, slot: null, gene: -1 }));
        e.dataTransfer.effectAllowed = "move";
      }}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      <CommandSkin state={hover ? "primal-card-hover" : "primal-card"} />
      {/* 行 770-772 —— 左侧 3px 品质条 */}
      <span
        style={{
          position: "absolute",
          left: "3px",
          top: "5px",
          bottom: "5px",
          width: "3px",
          borderRadius: "1.5px",
          background: qb,
        }}
      />
      <div style={{ position: "relative", padding: "8px 10px 8px 12px" }}>
        <div style={{ display: "flex", alignItems: "flex-start" }}>
          <AssetImage
            path={assetPath(m.icon)}
            width={34}
            height={34}
            fit="contain"
            style={{ marginRight: "9px", flexShrink: 0 }}
          />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center" }}>
              <span style={{ fontSize: "14px", fontWeight: 600, color: "#ffffff" }}>{m.name}</span>
              <span style={{ marginLeft: "6px" }}>
                <Badge text={qualityLabel(q)} fg={qb} />
                <Badge text={"剩余 ×" + m.spare} fg={m.spare > 0 ? JADE : QUIET} />
              </span>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", marginTop: "2px" }}>
              {tab === "organ" ? <CostPill icon={SUPPLY_ICON} text={"容量 " + m.cost} color={ACCENT} /> : null}
              <CostPill icon={MINERAL_ICON} text={"+" + fee.minerals} color="#e0ffff" />
              <CostPill icon={GAS_ICON} text={"+" + fee.gas} color={JADE} />
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", flexShrink: 0 }}>
            <ChamberButton
              disabled={!can}
              style={{ minHeight: "28px", padding: "3px 11px" }}
              onClick={() => onEquip(mid)}
            >
              装配
            </ChamberButton>
            {hasReplace && onReplace ? (
              <ChamberButton
                disabled={!can}
                style={{ minHeight: "28px", padding: "3px 9px" }}
                onClick={() => onReplace(mid)}
              >
                替换所选
              </ChamberButton>
            ) : null}
          </div>
        </div>
        {/* 行 805 —— 描述：显性取 half，其余取 description */}
        <Line size={12.5} color={QUIET} style={{ margin: "5px 0 0" }}>
          {dominant ? m.half || m.description : m.description}
        </Line>
      </div>
    </div>
  );
}

/** 行 181-189 PillBadge 的内联版（本文件只在模块卡里用到带 title 的用法）。 */
function Badge({ text, fg, title }: { text: string; fg: string; title?: string }) {
  return (
    <span
      title={title}
      style={{
        display: "inline-block",
        borderRadius: "3px",
        border: "1px solid " + fg,
        background: "rgba(80,140,105,0.157)",
        padding: "1px 6px",
        margin: "2px 5px 2px 0",
        fontSize: "11.5px",
        color: fg,
      }}
    >
      {text}
    </span>
  );
}
