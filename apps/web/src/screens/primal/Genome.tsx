import { highlightDescription } from "../../ui/textHighlights";
/**
 * 右翼「基因工坊」—— PrimalChamber.xaml.cs:537-818。
 * 三块：器官槽位（DrawSlots:537-600）、双螺旋基因序列（DrawGenes:643-731）、
 * 可装配模块列表（DrawInventorySection:733-818）。
 * 每表达 5 格（行 690 的 for (n = 0; n < 5; n++)），格子是 46×46 的 SlotTile，
 * 两股序列坐在同一架 DNA 梯上（Organism.tsx 的 DnaLadder）；核心谱系在 CorePlate 里。
 */
import { rankColor } from "../../ui/commander";
import { Button, Card, SectionHeader } from "../../ui/commander";
import { CostPill, GAS_ICON, IconBox, MINERAL_ICON, Pill, qualityLabel, SUPPLY_ICON, assetPath } from "./bits";
import { DnaLadder } from "./Organism";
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
  return props.tab === "organ" ? <SlotSection {...props} slots={props.unit.slots ?? []} /> : <GeneSection {...props} />;
}

/** 行 543-600 —— 器官槽位（体内先、体外后）：一排骨槽。 */
function SlotSection({
  slots,
  slotId,
  expression,
  editable,
  hoverKey,
  onSelectSlot,
  onHoverKey,
  onPreviewHover,
  edit,
  state,
  unit,
  onlySpare,
  onToggleOnlySpare,
}: GenomeProps & { slots: Slot[] }) {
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
      <SectionHeader title="器官槽位" sub={"已装配 " + slots.filter((s) => s.module !== "").length + " / " + slots.length} />
      {groups.map((g) => (
        <div key={g.zone} className="pm-socket-zone" data-zone={g.zone}>
          {/* 行 545-552 —— 区域标签 */}
          <span className="pm-zone-label">{g.zone === "internal" ? "体内" : "体外"}</span>
          <div className="pm-sockets">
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

      {/* 行 565-595 —— 选中槽位的详情（左边品质条） */}
      <Card stripe={current === "" ? undefined : rankColor(quality)} style={{ padding: "9px 11px" }}>
        <div className="pm-detail">
          <div className="pm-detail-text">
            <span className="pm-detail-title">
              {(active?.name ?? "") + "　/　" + (current === "" ? "等待装配器官" : inventory[current]?.name ?? "")}
            </span>
            {current !== "" ? <span className="ck-card-text">{highlightDescription(inventory[current]?.description ?? "")}</span> : null}
          </div>
          {current !== "" ? (
            <Button size="sm" disabled={!editable} onClick={() => edit("organ", { slot: active?.id ?? "" })}>
              卸下
            </Button>
          ) : null}
        </div>
      </Card>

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

/** 行 643-731 —— 双螺旋基因序列：每表达固定 5 格，两股坐在同一架 DNA 梯上。 */
function GeneSection({
  unit,
  gene,
  expression,
  hoverKey,
  editable,
  onSelectGene,
  onSetExpression,
  onHoverKey,
  onPreviewHover,
  edit,
  state,
  onlySpare,
  onToggleOnlySpare,
}: GenomeProps) {
  const inventory = state.inventory;
  const genes = unit.genes ?? [];
  const allowed = unit.expressions ?? [];
  const geneName = (i: number) => inventory[genes[i]?.module]?.name ?? "";

  return (
    <>
      {gene === -2 ? (
        <>
          <SectionHeader title="核心基因 · 固有" />
          {(unit.core.traits ?? []).map((t, i) => (
            <span key={"ct" + i} className="pm-hint">
              {typeof t === "string" ? t : t.name + "　" + t.description}
            </span>
          ))}
        </>
      ) : null}

      <SectionHeader title="双螺旋基因序列" sub={genes.length + " 条"} />
      <span className="pm-hint">
        {allowed.length === 2
          ? "显性基因在单位诞生时直接生效；隐性基因需在原始决斗后激发。"
          : allowed[0] === "recessive"
            ? "德哈卡每次升级将从序列中随机激发一条隐性基因。"
            : "此原始物种仅可编排显性基因。"}
      </span>

      <div className="pm-dna">
        <DnaLadder rows={allowed.length} />
        {allowed.map((expr) => {
          const indices = genes.map((g, i) => (g.expression === expr ? i : -1)).filter((i) => i >= 0);
          return (
            <div key={expr} className="pm-dna-line">
              {/* 行 665-669 —— 表达标签 */}
              <span className="pm-dna-label" data-expr={expr}>
                {exprName(expr)}
                <span className="pm-dna-count">{indices.length}/5</span>
              </span>
              <div className="pm-dna-row">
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
      </div>

      {/* 行 690-717 —— 选中基因的工具条 */}
      {genes.length > 0 && gene >= 0 ? (
        <Card stripe={rankColor(inventory[genes[gene]?.module]?.quality ?? 1)} style={{ padding: "9px 11px" }}>
          <span className="pm-detail-title">
            {geneName(gene) + "　/　" + exprName(genes[gene]?.expression ?? "")}
          </span>
          <div className="pm-actions">
            <Button size="sm" disabled={!editable || gene <= 0} onClick={() => edit("move", { index: gene, target: gene - 1 })}>
              前移
            </Button>
            <Button
              size="sm"
              disabled={!editable || gene + 1 >= genes.length}
              onClick={() => edit("move", { index: gene, target: gene + 1 })}
            >
              后移
            </Button>
            {allowed.length > 1 ? (
              <Button
                size="sm"
                disabled={!editable}
                onClick={() =>
                  edit("expression", {
                    index: gene,
                    expr: genes[gene]?.expression === "dominant" ? "recessive" : "dominant",
                  })
                }
              >
                {"转为" + exprName(genes[gene]?.expression === "dominant" ? "recessive" : "dominant")}
              </Button>
            ) : null}
            <Button size="sm" variant="danger" disabled={!editable} onClick={() => edit("remove", { index: gene })}>
              卸下
            </Button>
          </div>
        </Card>
      ) : null}

      {/* 行 688-696 —— 序列注入 */}
      <div className="pm-actions">
        {allowed.map((expr) => (
          <Button
            key={expr}
            size="sm"
            variant={expression === expr ? "primary" : "default"}
            onClick={() => onSetExpression(expr)}
          >
            {exprName(expr) + "序列注入"}
          </Button>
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
      <SectionHeader
        title={tab === "organ" ? "可装配器官模块" : "可注入基因片段"}
        right={
          <Button size="sm" variant="ghost" onClick={onToggleOnlySpare}>
            {onlySpare ? "仅有库存 (" + inStock + ")" : "全部 (" + choices.length + ")"}
          </Button>
        }
      />

      {list.length === 0 ? (
        <span className="pm-hint">
          {choices.length === 0
            ? "背包中暂无与此位置兼容的模块。"
            : "当前有库存的兼容模块为空，可点击右上角切换“全部”。"}
        </span>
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

/** 行 764-816 —— 模块卡：品质条 + 图标 + 名称/品质/库存 + 费用 + 装配按钮。 */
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
  const q = m.quality ?? 1;
  // 行 758-759 —— 隐性序列用 recessiveCost，显性/器官用 dominantCost
  const recessiveFee = tab === "gene" && expression !== "dominant";
  const fee = recessiveFee ? m.recessiveCost : m.dominantCost;
  const dominant = tab === "gene" && expression === "dominant";
  const can = editable && m.spare > 0;

  return (
    <div
      title={m.details || undefined}
      draggable={m.spare > 0 && editable}
      onDragStart={(e) => {
        if (!(m.spare > 0 && editable)) return;
        e.dataTransfer.setData(CYCLE_MIME, JSON.stringify({ module: mid, slot: null, gene: -1 }));
        e.dataTransfer.effectAllowed = "move";
      }}
    >
      <Card stripe={rankColor(q)} interactive disabled={m.spare > 0 ? undefined : true} className="pm-module">
        <div className="pm-module-head">
          <IconBox icon={m.icon} quality={q} size={38} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div className="pm-module-title">
              <span className="ck-card-title">{m.name}</span>
              <Pill text={qualityLabel(q)} color={rankColor(q)} />
              <Pill text={"剩余 ×" + m.spare} color={m.spare > 0 ? "var(--ck-ok)" : "var(--ck-fg-mute)"} />
            </div>
            <div className="pm-module-costs">
              {tab === "organ" ? <CostPill icon={SUPPLY_ICON} text={"容量 " + m.cost} color="var(--ck-accent)" /> : null}
              <CostPill icon={MINERAL_ICON} text={"+" + fee.minerals} color="var(--ck-fg)" />
              <CostPill icon={GAS_ICON} text={"+" + fee.gas} color="var(--ck-ok)" />
            </div>
          </div>
          <div className="pm-module-buttons">
            <Button size="sm" variant="primary" disabled={!can} onClick={() => onEquip(mid)}>
              装配
            </Button>
            {hasReplace && onReplace ? (
              <Button size="sm" disabled={!can} onClick={() => onReplace(mid)}>
                替换所选
              </Button>
            ) : null}
          </div>
        </div>
        {/* 行 805 —— 描述：显性取 half，其余取 description */}
        <span className="ck-card-text">{highlightDescription(dominant ? m.half || m.description : m.description)}</span>
      </Card>
    </div>
  );
}
