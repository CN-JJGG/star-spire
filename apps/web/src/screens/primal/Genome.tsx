import { Tooltip } from "@fluentui/react-components";
import { useState } from "react";
import { highlightDescription } from "../../ui/textHighlights";
import { rankColor } from "../../ui/commander";
import { Button, Card, SectionHeader } from "../../ui/commander";
import { CostPill, GAS_ICON, IconBox, MINERAL_ICON, Pill, qualityLabel, assetPath } from "./bits";
import { SlotTile } from "./Tile";
import { CYCLE_MIME, type DragCycle, type EditArgs, type Module, type PrimalFrame, type Slot, type Unit } from "./types";

/** 行 477 —— ExprName。 */
function exprName(s: string): string {
  return s === "dominant" ? "显性" : "隐性";
}

export interface GenomeProps {
  targets: string[] | null;
  onOrgan: (action: string, slot: string, d?: DragCycle) => void;
  onFocusOrgan: (id: string) => void;
  allOrgans: boolean;
  setAllOrgans: (all: boolean) => void;
  categories: string[] | null;
  setCategories: (names: string[] | null) => void;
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
  slots, targets, onOrgan, onFocusOrgan, allOrgans, setAllOrgans, categories, setCategories,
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
  const used = slots.reduce((sum, s) => sum + (inventory[s.module]?.cost ?? 0), 0);
  const room = Math.min(state.limit - used, state.capacity - state.used) + (inventory[current]?.cost ?? 0);
  const organs = Object.keys(inventory).filter(id => inventory[id].kind === "organ");
  const groupsOf = (id: string) => inventory[id].categories ?? ["其他"];
  const names = [...new Set(organs.flatMap(groupsOf))].sort((a,b) => a.localeCompare(b,"zh"));
  const selected = categories ?? names;
  const filtered = organs.filter(id => groupsOf(id).some(name => selected.includes(name)));
  const mFits = (s: Slot, id: string) => inventory[id].cost <= Math.min(state.limit - used, state.capacity - state.used) + (inventory[s.module]?.cost ?? 0);
  const destination = (id: string) => {
    const fits = (s: Slot) => s.module !== id && s.choices.includes(id) &&
      mFits(s,id);
    if (active && fits(active)) return active;
    return allOrgans ? slots.find(s => !s.module && fits(s)) : undefined;
  };
  const quality = current ? inventory[current]?.quality ?? 1 : 0;

  return (
    <>
      <SectionHeader title="器官槽位" sub={`已装 ${slots.filter(s => s.module).length}/${slots.length}　个体容量 ${used}/${state.limit}`} />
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
                <div key={sl.id} className="pm-slot-label" data-match={targets?.includes(sl.id)} data-active={sl.id === slotId}>
                <SlotTile
                  caption={sl.name}
                  icon={mod ? assetPath(mod.icon) : ""}
                  filled={mid !== ""}
                  selected={sl.id === slotId}
                  quality={mid !== "" ? mod?.quality ?? 1 : 0}
                  hovered={hoverKey === key}
                  tip={
                    mid === ""
                      ? sl.name + " · 空槽（点击选择或拖入器官）"
                      : mod ? <OrganTip m={mod} hint="拖回背包或右键卸下" /> : sl.name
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
                      ? (d) => onOrgan("drop", sl.id, d)
                      : undefined
                  }
                />
                <span>{sl.name}</span>
                </div>
              );
            })}
          </div>
        </div>
      ))}

      {/* 行 565-595 —— 选中槽位的详情（左边品质条） */}
      {current && <Card stripe={current === "" ? undefined : rankColor(quality)} style={{ padding: "9px 11px" }}>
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
      </Card>}

      <OrganBag slots={slots} editable={editable} unload={slot => edit("organ", { slot })}>
      <InventorySection
        key={unit.id}
        row={allOrgans ? { choices: filtered } : active ?? { choices: [] }}
        focusOrgan={onFocusOrgan}
        organAction={id => {
          const dest = destination(id);
          if (dest) return { text: (dest.module ? "替换 · " : "装配 · ") + dest.name, enabled: true };
          const compatible = slots.filter(s => s.choices.includes(id));
          return { text: !compatible.length ? "当前单位不适配" : compatible.some(s => s.module !== id && mFits(s, id)) ? "拖至高亮槽位替换" : compatible.every(s => s.module === id) ? "已装配" : "容量不足", enabled: false };
        }}
        filters={<>
          <div className="pm-switch">
            <button type="button" aria-pressed={allOrgans} onClick={() => setAllOrgans(true)}>全部器官</button>
            <button type="button" aria-pressed={!allOrgans} onClick={() => setAllOrgans(false)}>当前槽位</button>
          </div>
          {allOrgans && <div className="pm-filters">
            <div><button type="button" onClick={() => setCategories(null)}>全部选择</button>
            <button type="button" onClick={() => setCategories([])}>全部取消</button></div>
            {names.map(name => <button type="button" key={name} aria-pressed={selected.includes(name)}
              onClick={() => setCategories(selected.includes(name) ? selected.filter(n => n !== name) : [...selected, name])}>{name}</button>)}
          </div>}
        </>}
        room={room}
        replacing={!!current}
        context={allOrgans ? "分类 " + selected.length + "/" + names.length : active?.name}
        inventory={inventory}
        tab="organ"
        expression={expression}
        onlySpare={onlySpare}
        editable={editable}
        onToggleOnlySpare={onToggleOnlySpare}
        onEquip={mid => { const dest = destination(mid); if (dest) edit("organ", { module: mid, slot: dest.id }); }}
        onReplace={null}
      />
      </OrganBag>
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
                              if (d.gene >= 0 && genes[d.gene]?.expression !== expr) edit("expression", { index: d.gene, expr });
                              else if (d.gene >= 0 && index >= 0) edit("move", { index: d.gene, target: index });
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
        key={unit.id}
        row={unit}
        full={genes.filter(g => g.expression === expression).length >= 5}
        context={exprName(expression) + "序列"}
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
  row, room, replacing, full, context, filters, focusOrgan, organAction,
  inventory,
  tab,
  expression,
  onlySpare,
  editable,
  onToggleOnlySpare,
  onEquip,
  onReplace,
}: {
  row: Pick<Slot, "choices">;
  filters?: React.ReactNode;
  focusOrgan?: (mid: string) => void;
  organAction?: (mid: string) => { text: string; enabled: boolean };
  room?: number;
  replacing?: boolean;
  full?: boolean;
  context?: string;
  inventory: Record<string, Module>;
  tab: "organ" | "gene";
  expression: string;
  onlySpare: boolean;
  editable: boolean;
  onToggleOnlySpare: () => void;
  onEquip: (mid: string) => void;
  onReplace: ((mid: string) => void) | null;
}) {
  const [cards, setCards] = useState(() => {
    try { return localStorage.getItem("spire.primal.bagView") === "cards"; } catch { return false; }
  });
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"rank" | "cost">("rank");
  const choices = (row.choices ?? []).filter(id => inventory[id]?.kind === tab);
  const inStock = choices.filter((mid) => (inventory[mid]?.spare ?? 0) > 0).length;
  const list = choices.filter(mid => {
    const m = inventory[mid];
    return (!onlySpare || m.spare > 0) && (m.name + " " + m.description).includes(query.trim());
  }).sort((a, b) => {
    const x = inventory[a], y = inventory[b];
    const price = (m: Module) => {
      const fee = expression === "recessive" && tab === "gene" ? m.recessiveCost : m.dominantCost;
      return tab === "organ" ? m.cost : Number(fee.minerals) + Number(fee.gas);
    };
    return Number(y.spare > 0) - Number(x.spare > 0) ||
      (sort === "cost" ? price(x) - price(y) : y.quality - x.quality) || x.name.localeCompare(y.name, "zh");
  });

  return (
    <>
      <SectionHeader
        title={tab === "organ" ? "器官背包" : "适配基因"}
        right={
          <div className="pm-bag-settings">
          {tab === "organ" && <div className="pm-switch" role="group" aria-label="背包视图">
            {["图标", "卡牌"].map((label,i) => (
              <button key={label} type="button" aria-pressed={cards === !!i} onClick={() => {
                setCards(!!i);
                try { localStorage.setItem("spire.primal.bagView", i ? "cards" : "icons"); } catch { /* session only */ }
              }}>{label}</button>
            ))}
          </div>}
          <Button size="sm" variant="ghost" onClick={onToggleOnlySpare}>
            {onlySpare ? "仅有库存 (" + inStock + ")" : "全部 (" + choices.length + ")"}
          </Button>
          </div>
        }
      />

      {filters}
      <div className="pm-tools">
        <div className="pm-context">
          <strong>{context}</strong>
          <span>{room != null ? (replacing ? "替换可用 " : "可用容量 ") + room : full ? "已满，可替换" : "可注入"}　{list.length} 项</span>
        </div>
        <div className="pm-search">
          <input type="search" aria-label="检索器官或基因" placeholder="搜索名称或效果" value={query}
            onChange={e => setQuery(e.currentTarget.value)} onKeyDown={e => {
              if (e.key === "Escape" && query) { e.stopPropagation(); setQuery(""); }
            }} />
          <Button size="sm" variant="ghost" onClick={() => setSort(sort === "rank" ? "cost" : "rank")}>
            {sort === "rank" ? "品质 ↓" : tab === "organ" ? "容量 ↑" : "费用 ↑"}
          </Button>
        </div>
      </div>
      <div key={tab + cards} className={tab === "organ" && list.length ? cards ? "pm-items pm-organ-cards" : "pm-items" : "pm-card-list"}>
      {list.length === 0 ? (
        <span className="pm-hint">
          {query.trim() ? "没有匹配项，请更换关键词。" : filters && context?.startsWith("分类 0/") ? "请选择器官类别。" : choices.length === 0
            ? "背包中暂无可装配于此位置的条目。"
            : "当前有库存的可装配条目为空，可点击右上角切换“全部”。"}
        </span>
      ) : (
        list.map((mid) => {
          const m = inventory[mid];
          if (!m) return null;
          return (
            <ModuleCard
              key={mid}
              cards={cards} focusOrgan={focusOrgan} action={organAction?.(mid)}
              mid={mid}
              m={m}
              tab={tab}
              expression={expression}
              editable={editable}
              reason={room != null && m.cost > room ? "容量不足" : full ? "序列已满" : ""}
              replacing={replacing}
              hasReplace={onReplace !== null}
              onEquip={onEquip}
              onReplace={onReplace}
            />
          );
        })
      )}
      </div>
    </>
  );
}

/** 行 764-816 —— 模块卡：品质条 + 图标 + 名称/品质/库存 + 费用 + 装配按钮。 */
function ModuleCard({
  cards, focusOrgan, action,
  mid,
  m,
  tab,
  expression,
  editable,
  reason, replacing, hasReplace,
  onEquip,
  onReplace,
}: {
  focusOrgan?: (mid: string) => void;
  cards: boolean;
  action?: { text: string; enabled: boolean };
  mid: string;
  m: Module;
  tab: "organ" | "gene";
  expression: string;
  editable: boolean;
  reason: string; replacing?: boolean; hasReplace: boolean;
  onEquip: (mid: string) => void;
  onReplace: ((mid: string) => void) | null;
}) {
  const q = m.quality ?? 1;
  // 行 758-759 —— 隐性序列用 recessiveCost，显性/器官用 dominantCost
  const recessiveFee = tab === "gene" && expression !== "dominant";
  const fee = recessiveFee ? m.recessiveCost : m.dominantCost;
  const dominant = tab === "gene" && expression === "dominant";
  const can = editable && m.spare > 0;

  if (tab === "organ") {
    const hint = !editable ? "仅预览" : !m.spare ? "已用完" : action?.text ?? "";
    return (
      <Tooltip relationship="description" content={cards ? (m.details || hint) : <OrganTip m={m} hint={hint} />} positioning={cards ? "before" : "above"}>
        <button type="button" className={cards ? "pm-organ-card" : "pm-item"} aria-label={m.name}
          onMouseEnter={() => focusOrgan?.(mid)} onMouseLeave={() => focusOrgan?.("")}
          onFocus={() => focusOrgan?.(mid)} onBlur={() => focusOrgan?.("")}
          aria-disabled={!can || !action?.enabled} data-empty={!m.spare || undefined}
          style={{ "--organ-quality": rankColor(q) } as React.CSSProperties} draggable={can}
          onClick={() => { if (can && action?.enabled) onEquip(mid); }}
          onDragStart={e => {
            if (!can) { e.preventDefault(); return; }
            e.dataTransfer.setData(CYCLE_MIME, JSON.stringify({ module: mid, slot: null, gene: -1 }));
            e.dataTransfer.effectAllowed = "move";
          }}>
          {cards ? <>
            <span className="pm-organ-thumb"><IconBox icon={m.icon} quality={q} size={46} /></span>
            <span className="pm-organ-main">
              <span className="pm-organ-name"><strong>{m.name}</strong><b>{qualityLabel(q)}</b><small>可用 {m.spare}/{m.count}</small></span>
              <span className="pm-organ-fee">
                <span>容量 {m.cost}</span>
                <CostPill icon={MINERAL_ICON} text={"+" + fee.minerals} color="var(--ck-fg)" />
                <CostPill icon={GAS_ICON} text={"+" + fee.gas} color="var(--ck-ok)" />
              </span>
            </span>
            <span className="pm-organ-desc">{highlightDescription(m.description)}</span>
            <span className="pm-organ-foot"><span>{m.categories?.join(" · ")}</span><strong>{hint}</strong></span>
          </> : <><IconBox icon={m.icon} quality={q} size={52} /><span>{m.spare}</span></>}
        </button>
      </Tooltip>
    );
  }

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
              <Pill text={"可用 " + m.spare + "/" + m.count} color={m.spare > 0 ? "var(--ck-ok)" : "var(--ck-fg-mute)"} />
            </div>
            <div className="pm-module-costs">
              <CostPill icon={MINERAL_ICON} text={"+" + fee.minerals} color="var(--ck-fg)" />
              <CostPill icon={GAS_ICON} text={"+" + fee.gas} color="var(--ck-ok)" />
            </div>
          </div>
          <div className="pm-module-buttons">
            <Button size="sm" variant="primary" disabled={!can || !!reason} onClick={() => onEquip(mid)}>
              {!m.spare ? "已用完" : reason || (replacing ? "替换" : tab === "gene" ? "注入" : "装配")}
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

function OrganTip({ m, hint }: { m: Module; hint: string }) {
  return (
    <span className="pm-organ-tip">
      <strong style={{ color: rankColor(m.quality) }}>{m.name} · {qualityLabel(m.quality)}</strong>
      <span>{highlightDescription(m.description)}</span>
      <span>容量 {m.cost}　晶体矿 +{m.dominantCost.minerals}　瓦斯 +{m.dominantCost.gas}</span>
      <span>可用 {m.spare}/{m.count}　{hint}</span>
    </span>
  );
}

function OrganBag({ slots, editable, unload, children }: {
  slots: Slot[]; editable: boolean; unload: (slot: string) => void; children: React.ReactNode;
}) {
  const [over, setOver] = useState(false);
  return (
    <section className="pm-bag" data-over={over || undefined} aria-label="器官背包"
      onDragOver={e => {
        if (!editable || !e.dataTransfer.types.includes(CYCLE_MIME)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
        setOver(true);
      }}
      onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false); }}
      onDrop={e => {
        setOver(false);
        if (!editable || !e.dataTransfer.types.includes(CYCLE_MIME)) return;
        e.preventDefault();
        try {
          const d = JSON.parse(e.dataTransfer.getData(CYCLE_MIME));
          if (d?.gene === -1 && d.slot && slots.some(s => s.id === d.slot && s.module && s.module === d.module)) unload(d.slot);
        } catch { return; }
      }}>
      {children}
    </section>
  );
}
