import { useEffect, useRef, useState, type DragEvent, type ReactNode } from "react";
import { Button } from "../../ui/Button";
import { Empty } from "../../ui/blocks";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import type { PrimalFrame, PrimalModule, PrimalSlot, PrimalUnit } from "../../protocol/events";
import type { PrimalExpression } from "../../protocol/actions";
import { t, useLang, type Key } from "../../i18n";
import { useTip } from "../route/Tip";
import { SectionCard, fill, fillNodes } from "./parts";

/**
 * 原始进化腔（德哈卡分支）。
 * Kivy 源：slay_dehaka_ui.EvolutionEditor —— 标题 18、六类槽位网格（行高 48、间距 7、列宽 62）、
 * 槽位标题条 10、工具提示 12、页脚 32、「显 X · 隐 Y」；SLOT_NAMES / ZONE_NAMES 照抄该文件头部常量。
 * 帧字段来自 primal_chamber.PrimalChamber.snapshot（units/inventory/capacity/used/limit/dirty）
 * 加 actions/facility.py 的 visit/message；改造指令按 PrimalChamber.change 实际读的键发
 * primal_edit（op/unit/module/slot/index/targetSlot/target/expression）。槽位帧没到就显示等待，
 * 不拿占位数据顶替。
 * 3D：直接挂 /stage/primal/scene.html（Theme/Commanders/primal 的 three.js 页面，后端已配 /stage 路由），
 * 不重写渲染器；加载失败或 6 秒没 onload 就落到静态槽位网格，不白屏。
 * 交互照 slay_dehaka_ui.py（parity-gaps 1.11）：
 * - 拖拽：on_touch_down/move/up（:89-128）+ drag_icon/finish_drop（:429-559）。背包模块放进兼容槽位发
 *   op=organ（stage_module :772-805）；已装模块拖到另一槽位发 op=swap（move_equipped :506-539）。
 * - 右键槽位 = clear_slot（:93-94, :807-812）：op=organ 不带 module → genetics.set_module(None, slot)，
 *   卸下并归还背包；仍是草稿，要「确认改造」才落盘（与 Kivy 的预览语义一致）。
 * - 落点不兼容只报原因、不发动作（:556-558「此模块不兼容该位置。」），判定用帧里的 slot.choices
 *   （primal_chamber.snapshot 用 genetics.compatible 算的，同一份规则）。
 * 其余交互也照该文件移植（Kivy 行号见下，动作参数就是 primal_chamber.PrimalChamber.change 读的键）：
 * - 拖回背包 = 卸下（:546-547 → move_equipped 没有落点）：器官发 op=organ 不带 module，基因发 op=remove。
 * - DNA 链段排序（:498-521 move_equipped 基因分支）：条目拖到条目发 op=move（index → target）；
 *   拖到「添加」区 = 移到末尾（:518-519 弹出后 insert(len)）；背包基因 → 条目发 op=replace（:782-789，
 *   表达沿用原条目）；背包基因 → 添加区发 op=append（:790-795；表达取 unit.expressions[0]，
 *   同 :168 的 'dominant' 与 :856 的「不支持就退回 gene_expressions(unit)[0]」）。
 * - 表达切换（:672-685）：op=expression；同一表达不重复发，unit.expressions 之外的表达不渲染按钮。
 * - 逐条卸下（:687-692）与右键条目（:95-96）：op=remove。
 * - 基因分页（:168 gene_page_size=12、:362-366 页夹取、:923-928 上下页按钮）：纯界面状态，不发动作。
 * - 核心基因块 dna:0（:382 不兼容、:386-388 说明、:553-555 落点拒绝）：显示核心名，落点一律只报原因。
 * - 器官分层（:232-234 三个按钮、:694-698 select_layer、:719 拿它筛 3D 地标）：纯界面状态；
 *   本屏没有 3D 地标层，同一条状态筛的是槽位网格（差异写在 docs/parity-gaps.md 1.11）。
 * 仍缺（要 3D 资源，未做）：动画循环与幼体↔巨兽（:822-843 读 viewport.asset 的 clips / stages，
 * 帧里没有这两个字段——只有渲染器有）。
 * tooltip 走 ../route/Tip 的 markup 卡片，正文照 slay_dehaka_ui.tooltip_text（:386-405）：
 * 槽位 = 区域 · 名称 + 已装模块名 + 模块说明；库存模块 = 名称 + 说明 + 占用/库存/闲置
 * + 兼容性（帧的 compatible，来源 slay_dehaka_genetics.py:302 compatible）。
 */

const SLOT_NAMES: Record<string, Key> = {
  body: "facility.primal.slot.body", carapace: "facility.primal.slot.carapace", weapon: "facility.primal.slot.weapon",
  mobility: "facility.primal.slot.mobility", gland: "facility.primal.slot.gland", gene: "facility.primal.slot.gene",
};
const SLOT_ORDER = ["body", "carapace", "weapon", "mobility", "gland", "gene"];
const ZONE_NAMES: Record<string, Key> = {
  internal: "facility.primal.zone.internal", external: "facility.primal.zone.external", gene: "facility.primal.zone.gene",
};
const EXPRESSION_NAMES: Record<string, Key> = {
  dominant: "facility.primal.expression.dominant", recessive: "facility.primal.expression.recessive",
};
const KIND_NAMES: Record<string, Key> = { organ: "facility.primal.kind.organ", gene: "facility.primal.kind.gene" };

/** 帧里的键认不出就原样显示（槽位 / 区域 / 显隐 / 类别都是后端字段）。 */
const named = (table: Record<string, Key>, value: string) => (value in table ? t(table[value]) : value);
const STAGE_TIMEOUT_MS = 6000;
/** 基因分页每页 12 条（slay_dehaka_ui.py:168 gene_page_size=12）。 */
const GENE_PAGE_SIZE = 12;
/** 器官分层三个按钮，caption 照 slay_dehaka_ui.py:232-234。 */
const LAYERS: { key: "all" | "internal" | "external"; zh: string; en: string }[] = [
  { key: "all", zh: "全部器官", en: "All organs" },
  { key: "internal", zh: "体内器官", en: "Internal organs" },
  { key: "external", zh: "体外器官", en: "External organs" },
];
/** 表达只有显性/隐性（slay_dehaka_genetics.GENE_EXPRESSIONS），其他值按显性处理。 */
const asExpression = (value: string | undefined): PrimalExpression => (value === "recessive" ? "recessive" : "dominant");
/** 帧里没有词条的提示（i18n 表不归本屏改，与 Route.tsx 的 panelsClosed 同一写法）。 */
const L = (lang: string, zh: string, en: string) => (lang === "enUS" ? en : zh);

/** scene.html 回执（Theme/Commanders/primal/scene.js 的 post(...)）；只驱动视图，不发游戏动作。 */
type SceneMessage =
  | { type: "ready" }
  | { type: "model"; clips: string[]; stages: string[]; stage: string }
  | { type: "clip"; name: string }
  | { type: "pick"; slot: string; index: number }
  | { type: "move"; index: number; target: number }
  | { type: "error"; message: string };

/** Kivy 的 animation_button 文案（slay_dehaka_ui.py:833）与幼体/巨兽（:899）。 */
const CLIP_NAMES: Record<string, { zh: string; en: string }> = {
  Idle: { zh: "待机", en: "Idle" }, Walk: { zh: "移动", en: "Walk" }, Attack: { zh: "攻击", en: "Attack" },
};
const STAGE_NAMES: Record<string, { zh: string; en: string }> = {
  young: { zh: "幼体", en: "Young" }, mammoth: { zh: "巨兽", en: "Mammoth" },
};
/** 认不出的模型名 / 阶段 id 原样显示（同 named()）。 */
const wordOf = (table: Record<string, { zh: string; en: string }>, value: string, lang: string) =>
  (table[value] ? L(lang, table[value].zh, table[value].en) : value);

const text = (value: unknown) => (typeof value === "string" ? value : "");
const num = (value: unknown) => (typeof value === "number" ? value : 0);
const object = (value: unknown) => (value && typeof value === "object" ? (value as Record<string, unknown>) : null);
const list = (value: unknown) => (Array.isArray(value) ? value : []);

function slotOf(value: unknown): PrimalSlot | null {
  const row = object(value);
  if (!row || typeof row.id !== "string") return null;
  return {
    id: row.id,
    name: text(row.name),
    zone: text(row.zone),
    anchor: text(row.anchor),
    module: text(row.module),
    choices: list(row.choices).flatMap((entry) => (typeof entry === "string" ? [entry] : [])),
  };
}

function unitOf(value: unknown): PrimalUnit | null {
  const row = object(value);
  if (!row || typeof row.id !== "string") return null;
  const core = object(row.core);
  return {
    id: row.id,
    name: text(row.name) || row.id,
    icon: text(row.icon),
    kind: text(row.kind),
    unlocked: row.unlocked === true,
    core: {
      name: text(core?.name),
      description: text(core?.description),
      traits: list(core?.traits).flatMap((entry) => {
        const trait = object(entry);
        return trait && typeof trait.native_id === "string"
          ? [{
              native_id: trait.native_id,
              name: text(trait.name),
              description: text(trait.description),
              activation: text(trait.activation),
            }]
          : [];
      }),
    },
    slots: list(row.slots).flatMap((entry) => {
      const slot = slotOf(entry);
      return slot ? [slot] : [];
    }),
    expressions: list(row.expressions).flatMap((entry) => (typeof entry === "string" ? [entry] : [])),
    genes: list(row.genes).flatMap((entry) => {
      const gene = object(entry);
      return gene && typeof gene.module === "string"
        ? [{ module: gene.module, expression: text(gene.expression) }]
        : [];
    }),
    choices: list(row.choices).flatMap((entry) => (typeof entry === "string" ? [entry] : [])),
    compatible: list(row.compatible).flatMap((entry) => (typeof entry === "string" ? [entry] : [])),
    used: num(row.used),
    cost: { minerals: num(object(row.cost)?.minerals), gas: num(object(row.cost)?.gas) },
    bonuses: text(row.bonuses),
    special_bonuses: list(row.special_bonuses).flatMap((entry) => {
      const bonus = object(entry);
      return bonus ? [{ name: text(bonus.name), text: text(bonus.text) }] : [];
    }),
    recessive_bonuses: list(row.recessive_bonuses).flatMap((entry) => {
      const bonus = object(entry);
      return bonus ? [{ name: text(bonus.name), text: text(bonus.text) }] : [];
    }),
  };
}

export interface InventoryModule extends PrimalModule { id: string }

function moduleOf(id: string, value: unknown): InventoryModule | null {
  const row = object(value);
  if (!row) return null;
  const cost = (raw: unknown) => ({ minerals: num(object(raw)?.minerals), gas: num(object(raw)?.gas) });
  return {
    id,
    name: text(row.name) || id,
    description: text(row.description),
    half: text(row.half),
    details: text(row.details),
    kind: text(row.kind),
    dominantCost: cost(row.dominantCost),
    recessiveCost: cost(row.recessiveCost),
    icon: text(row.icon),
    quality: num(row.quality),
    count: num(row.count),
    spare: num(row.spare),
    cost: num(row.cost),
  };
}

export interface PrimalView extends PrimalFrame {
  units: PrimalUnit[];
  inventory: Record<string, InventoryModule>;
}

/** 把 useSession().primal 的 unknown 帧收窄成 snapshot 的形状；缺字段就是缺，不补假数据。 */
export function readPrimal(raw: Record<string, unknown> | null): PrimalView | null {
  if (!raw) return null;
  const inventory: Record<string, InventoryModule> = {};
  for (const [id, value] of Object.entries(object(raw.inventory) ?? {})) {
    const module = moduleOf(id, value);
    if (module) inventory[id] = module;
  }
  return {
    event: raw.event === "primal_error" ? "primal_error" : "primal",
    visit: typeof raw.visit === "number" ? raw.visit : null,
    message: text(raw.message),
    dirty: raw.dirty === true,
    capacity: num(raw.capacity),
    used: num(raw.used),
    limit: num(raw.limit),
    units: list(raw.units).flatMap((entry) => {
      const unit = unitOf(entry);
      return unit ? [unit] : [];
    }),
    inventory,
  };
}

const money = (cost: { minerals: number; gas: number }) =>
  [cost.minerals ? fill(t("facility.primal.minerals"), cost.minerals) : "",
    cost.gas ? fill(t("facility.primal.gas"), cost.gas) : ""]
    .filter(Boolean).join(" / ") || t("facility.primal.free");

export function PrimalPanels({ locked }: { locked: boolean }) {
  const lang = useLang(); // 兼容性提示走双语，跟着语言切换重渲染。
  // 设施屏一挂上就向会话要一次进化腔快照（真实后端：actions/facility.py 的 primal 分支）。
  useEffect(() => { send({ action: "primal_open" }); }, []);
  const view = readPrimal(useSession().primal);
  const [picked, setPicked] = useState<string | null>(null);
  const [choice, setChoice] = useState<string | null>(null);
  const [drag, setDrag] = useState<{ module: string; slot?: string; gene?: number } | null>(null);
  const [layer, setLayer] = useState<"all" | "internal" | "external">("all");
  const [genePage, setGenePage] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [stage, setStage] = useState<"loading" | "ready" | "failed">("loading");
  const [reload, setReload] = useState(0);
  /** 3D 回执：clips/stages 来自渲染器（Kivy 读 viewport.asset.clips / .info["stages"]，:822-843）。 */
  const [scene, setScene] = useState<{ clips: string[]; stages: string[]; stage: string; clip: string } | null>(null);
  /** 3D 里选中的链段（Kivy select_gene :699-702）或器官槽位，纯视图状态。 */
  const [focus, setFocus] = useState<{ kind: "gene"; index: number | null } | { kind: "organ"; slot: string } | null>(null);
  const [frameSeq, setFrameSeq] = useState(0);
  const stageFrame = useRef<HTMLIFrameElement | null>(null);

  const units = view?.units ?? [];
  const unit = units.find((row) => row.id === picked) ?? units[0] ?? null;
  const genes = unit?.genes ?? [];
  const dominant = genes.filter((gene) => gene.expression === "dominant").length;
  const inventory = Object.values(view?.inventory ?? {});
  const selected = choice ? view?.inventory[choice] ?? null : null;
  const moduleName = (id: string) => (id ? view?.inventory[id]?.name ?? id : "");
  const tip = useTip();

  /** 与 Kivy 同一份判定：兼容性只看帧里算好的 slot.choices（primal_chamber.snapshot → genetics.compatible）。 */
  const accepts = (tile: PrimalSlot, module: string) => tile.choices.includes(module);
  /** slay_dehaka_ui.py:557 的原文；不进 i18n 表（本屏词条表不归这次改动）。 */
  const notFit = () => setNotice(L(lang, "此模块不兼容该位置。", "This module does not fit that slot."));

  /** slay_dehaka_ui.py:405：区域 · 槽位名 + 已装模块（名称 + 说明）。 */
  const slotTip = (tile: PrimalSlot): ReactNode => {
    const module = tile.module ? view?.inventory[tile.module] : undefined;
    return (
      <>
        <b>{module ? module.name : tile.name}</b>{"\n"}
        {tile.zone ? `${named(ZONE_NAMES, tile.zone)} · ${tile.name}` : tile.name}
        {module ? `\n${module.description}` : ""}
        {"\n"}{fill(t("facility.primal.slotTooltip"), tile.name, named(ZONE_NAMES, tile.zone), tile.choices.length)}
      </>
    );
  };

  /** slay_dehaka_ui.py:399-401：名称 + 说明 + 占用/库存/闲置 + 当前单位是否兼容。 */
  const moduleTip = (module: InventoryModule): ReactNode => {
    // compatible 由后端用 genetics.compatible 算好（primal_chamber.py）；旧帧没有该键就不下结论。
    const compatible = unit?.compatible ? unit.compatible.includes(module.id) : true;
    return (
      <>
        <b>{module.name}</b>{"\n"}{module.description}
        {module.details ? `\n${module.details}` : ""}
        {"\n"}{fill(t("facility.primal.moduleMeta"), named(KIND_NAMES, module.kind), module.cost, module.count, module.spare)}
        {module.kind === "gene"
          ? fill(t("facility.primal.geneCost"), money(module.dominantCost), money(module.recessiveCost))
          : ""}
        {/* Kivy 的「拖至兼容位置；点击查看详情」提示：拖放已移植，兼容性仍由 slot.choices 判定。 */}
        {"\n"}{unit && !compatible
          ? L(lang, "当前单位不兼容。", "Incompatible with the current unit.")
          : L(lang, "可装入当前单位。", "Fits the current unit.")}
      </>
    );
  };

  useEffect(() => {
    const timer = window.setTimeout(
      () => setStage((current) => (current === "loading" ? "failed" : current)),
      STAGE_TIMEOUT_MS,
    );
    return () => window.clearTimeout(timer);
  }, [reload]);

  const edit = (
    op: "organ" | "save" | "discard" | "swap" | "append" | "remove" | "expression" | "move" | "replace",
    extra: { slot?: string; module?: string; targetSlot?: string; index?: number; target?: number; expression?: PrimalExpression } = {},
  ) => {
    if (!unit && op !== "save" && op !== "discard") return;
    send({
      action: "primal_edit",
      visit: view?.visit ?? undefined,
      op,
      unit: unit?.id,
      ...extra,
    });
  };

  /** 发消息给 iframe（scene.js 的 post/listen 走同源 postMessage）。 */
  const postToStage = (message: unknown) => stageFrame.current?.contentWindow?.postMessage(message, "*");

  /**
   * 发给 scene.html 的视图状态，键名照它的 show(value)。Kivy 里这些来自 viewport.asset / set_unit /
   * set_gene_entries（slay_dehaka_ui.py:858-859、slay_dehaka_renderer.py:526/811/818），
   * 网页里由帧 + 本屏选中项拼出来；纯视图，不进 draft、不发 primal_edit。
   */
  const sceneState = unit ? {
    mode: focus?.kind === "gene" ? "gene" : "organ",
    unit: unit.id,
    stage: scene?.stage || undefined,
    core: unit.core.name,
    layer,
    index: focus?.kind === "gene" ? focus.index ?? -2 : -2,
    slot: focus?.kind === "organ" ? focus.slot : "",
    genes: genes.map((gene) => ({
      module: gene.module,
      expression: gene.expression,
      quality: view?.inventory[gene.module]?.quality ?? 1,
    })),
    slots: unit.slots.filter((tile) => tile.zone !== "gene")
      .map(({ id, name, zone, anchor, module }) => ({ id, name, zone, anchor, module })),
    visuals: unit.slots.flatMap((tile) => (tile.zone !== "gene" && tile.module ? [tile.module] : [])),
  } : null;
  const sceneKey = sceneState ? JSON.stringify(sceneState) : "";

  useEffect(() => {
    if (!sceneState) return;
    postToStage({ op: "scene", value: sceneState });
  }, [sceneKey, frameSeq]);

  /** scene.html → 本屏：ready/model/clip 是视图回执；pick/move 是链段选择与重排（Kivy :498-505、:699-706）。 */
  const editRef = useRef(edit);
  editRef.current = edit;
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.source !== stageFrame.current?.contentWindow) return;
      const message = object(event.data) as unknown as SceneMessage | null;
      if (!message) return;
      if (message.type === "ready") {
        setStage("ready");
        setFrameSeq((n) => n + 1);
        return;
      }
      if (message.type === "model") {
        setScene((current) => ({
          clips: list(message.clips).flatMap((row) => (typeof row === "string" ? [row] : [])),
          stages: list(message.stages).flatMap((row) => (typeof row === "string" ? [row] : [])),
          stage: text(message.stage),
          clip: current?.clip ?? "Idle",
        }));
        return;
      }
      if (message.type === "clip") {
        setScene((current) => (current ? { ...current, clip: text(message.name) } : current));
        return;
      }
      if (message.type === "pick") {
        // 链段命中 = slot 空（-2 核心 / -1 新增 / >=0 链段，仍是 gene 模式）；器官地标才带 slot。
        if (message.slot) setFocus({ kind: "organ", slot: message.slot });
        else setFocus({ kind: "gene", index: message.index >= 0 ? message.index : null });
        return;
      }
      if (message.type === "move") {
        editRef.current("move", { index: message.index, target: message.target });
        return;
      }
      setNotice(text(message.message));
      setStage("failed");
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);

  /** Kivy stage_module（:772-805）：选中模块 → 点槽位。不兼容就只报原因，不发动作。 */
  const equip = (slot: PrimalSlot) => {
    if (locked || !unit) return;
    setNotice(null);
    if (choice) {
      if (!accepts(slot, choice)) return notFit();
      edit("organ", { slot: slot.id, module: choice });
    } else if (slot.module) edit("organ", { slot: slot.id });
  };

  /** 右键 = Kivy clear_slot（:807-812）：卸下该槽位并归还背包（op=organ 不带 module → set_module(None, slot)）。 */
  const clearSlot = (slot: PrimalSlot) => {
    if (locked || !unit || !slot.module) return;
    setNotice(null);
    edit("organ", { slot: slot.id });
  };

  /**
   * 私有 mime：CDP 合成的拖放没有 dragstart，落点要能从 dataTransfer 认出「从槽位还是第几条基因拖来的」
   * （Kivy 的 drag 字典带 role/slot，:432-437；浏览器这边只留得下字符串）。
   */
  const SLOT_MIME = "application/x-slay-primal-slot";
  const GENE_MIME = "application/x-slay-primal-gene";

  /** origin 为空 = 从背包拖出（Kivy role='bag'，:430-438）。 */
  const startDrag = (event: DragEvent<HTMLElement>, module: string, origin: { slot?: string; gene?: number } = {}) => {
    setNotice(null);
    setDrag({ module, ...origin });
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", module);
    event.dataTransfer.setData(SLOT_MIME, origin.slot ?? "");
    event.dataTransfer.setData(GENE_MIME, origin.gene === undefined ? "" : String(origin.gene));
  };

  const payloadOf = (event: DragEvent<HTMLElement>) => {
    const gene = event.dataTransfer.getData(GENE_MIME);
    return drag ?? {
      module: event.dataTransfer.getData("text/plain"),
      slot: event.dataTransfer.getData(SLOT_MIME) || undefined,
      gene: gene === "" ? undefined : Number(gene),
    };
  };

  /**
   * 放下（Kivy finish_drop :540-559）：背包 → 槽位发 organ；槽位 → 槽位发 swap（move_equipped :506-539）。
   * dragOver 一律 preventDefault —— 不接就收不到 drop，Kivy 也是松手时才说「此模块不兼容该位置。」。
   */
  const dropOn = (event: DragEvent<HTMLElement>, tile: PrimalSlot) => {
    event.preventDefault();
    const payload = payloadOf(event);
    setDrag(null);
    if (locked || !unit?.unlocked || !payload.module || payload.slot === tile.id) return;
    // 基因不能进器官槽位（slay_dehaka_ui.py:517「请将基因放入 DNA 可塑片段。」）。
    if (payload.gene !== undefined) {
      return setNotice(L(lang, "请将基因放入 DNA 可塑片段。", "Put genes into a DNA strand, not an organ slot."));
    }
    if (!accepts(tile, payload.module)) return notFit();
    setNotice(null);
    if (payload.slot) edit("swap", { slot: payload.slot, module: payload.module, targetSlot: tile.id });
    else edit("organ", { slot: tile.id, module: payload.module });
  };

  /** 新基因的表达默认值：Kivy :168 'dominant'，:856 单位不支持时退回 gene_expressions(unit)[0]。 */
  const defaultExpression = asExpression(unit?.expressions[0]);

  /**
   * 放下到基因条目（Kivy move_equipped 基因分支 :511-520、stage_module 替换 :782-789）：
   * 条目 → 条目 = 排序换位（op=move）；背包基因 → 条目 = 整条替换（op=replace，表达沿用原条目）。
   */
  const dropOnGene = (event: DragEvent<HTMLElement>, index: number) => {
    event.preventDefault();
    const payload = payloadOf(event);
    setDrag(null);
    if (locked || !unit?.unlocked || !payload.module) return;
    if (payload.gene !== undefined) {
      if (payload.gene === index) return;
      setNotice(null);
      return edit("move", { index: payload.gene, target: index });
    }
    if (payload.slot) return setNotice(L(lang, "请将器官放入兼容槽位。", "Put organs into a compatible organ slot."));
    if (!unit.choices.includes(payload.module)) return notFit();
    setNotice(null);
    edit("replace", { module: payload.module, index });
  };

  /** 基因添加区（Kivy gene:add：:390-392 说明、:790-795 追加、:518-519 拖到末尾）。 */
  const dropOnAdd = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    const payload = payloadOf(event);
    setDrag(null);
    if (locked || !unit?.unlocked || !payload.module) return;
    if (payload.gene !== undefined) {
      const last = genes.length - 1;      // 弹出源条目后 insert(len(entries)) 就是末尾
      if (payload.gene >= last) return;
      setNotice(null);
      return edit("move", { index: payload.gene, target: last });
    }
    if (payload.slot) return setNotice(L(lang, "请将器官放入兼容槽位。", "Put organs into a compatible organ slot."));
    if (!unit.choices.includes(payload.module)) return notFit();
    setNotice(null);
    edit("append", { module: payload.module, expression: defaultExpression });
  };

  /** 拖回背包 = 卸下（Kivy finish_drop :546-547 → move_equipped 没有落点：器官弹槽、基因弹条目）。 */
  const dropOnInventory = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    const payload = payloadOf(event);
    setDrag(null);
    if (locked || !unit?.unlocked || !payload.module) return;
    setNotice(null);
    if (payload.gene !== undefined) edit("remove", { index: payload.gene });
    else if (payload.slot) edit("organ", { slot: payload.slot });
  };

  /** 核心基因块 dna:0：固定，任何落点都只报原因、不发动作（:382、:386-388、:553-555）。 */
  const dropOnCore = (event: DragEvent<HTMLElement>) => {
    event.preventDefault();
    setDrag(null);
    if (locked) return;
    setNotice(L(lang, "核心基因固定，不能替换。", "The core gene is fixed and cannot be replaced."));
  };

  /** 表达切换 = Kivy change_gene_expression（:672-685）→ genetics.set_gene_expression；同一表达不重复发。 */
  const setGeneExpression = (index: number, expression: string) => {
    if (locked || !unit?.unlocked || genes[index]?.expression === expression) return;
    setNotice(null);
    edit("expression", { index, expression: asExpression(expression) });
  };

  /** 逐条卸下 = Kivy remove_gene（:687-692）；右键一条基因同理（:95-96）。 */
  const removeGene = (index: number) => {
    if (locked || !unit?.unlocked) return;
    setNotice(null);
    edit("remove", { index });
  };

  const allTiles: PrimalSlot[] = unit?.slots.length
    ? unit.slots
    : SLOT_ORDER.map((key) => ({ id: key, name: named(SLOT_NAMES, key), zone: key === "gene" ? "gene" : "", anchor: "", module: "", choices: [] }));
  /** 器官分层（:694-698）：Kivy 用它筛 3D 地标层（:719），本屏没有地标层，筛的是槽位网格。 */
  const tiles = layer === "all" ? allTiles : allTiles.filter((tile) => tile.zone === layer);

  /** 拖动中给落点标可放 / 不可放（Kivy 的 highlight(compatible/drop)，:78-87、:444-446）。 */
  const slotClass = (tile: PrimalSlot) => {
    const base = tile.module ? "facility__slot" : "facility__slot facility__slot--empty";
    if (!drag || locked) return base;
    return `${base} ${accepts(tile, drag.module) ? "facility__slot--drop" : "facility__slot--blocked"}`;
  };

  /** 基因条目的可放/不可放（同一条 highlight 规则：基因槽位只认帧里 unit.choices 的基因，:78-87）。 */
  const geneClass = (index: number) => {
    const base = genes[index]?.expression === "recessive" ? "facility__gene facility__gene--recessive" : "facility__gene";
    if (!drag || locked || drag.gene === index) return base;
    return `${base} ${unit?.choices.includes(drag.module) ? "facility__gene--drop" : "facility__gene--blocked"}`;
  };

  // 分页（Kivy gene_page_size=12、visible_gene_entries 的页夹取：:168、:362-366）。
  const pageCount = Math.max(1, Math.ceil(genes.length / GENE_PAGE_SIZE));
  const page = Math.min(Math.max(genePage, 0), pageCount - 1);
  const pageEntries = genes.map((gene, index) => ({ gene, index }))
    .slice(page * GENE_PAGE_SIZE, (page + 1) * GENE_PAGE_SIZE);

  return (
    <>
      <SectionCard
        title={t("facility.primal.title")}
        note={unit
          ? `${unit.name} · ${unit.unlocked ? t("facility.primal.unlocked") : t("facility.primal.locked")}`
          : t("facility.primal.awaitingFrame")}
        actions={<Button onClick={() => setStage("failed")}>{t("facility.primal.staticSlots")}</Button>}
      >
        <div className="facility__stage">
          <iframe
            key={reload}
            ref={stageFrame}
            className="facility__stage-frame"
            title={t("facility.primal.previewTitle")}
            src="/stage/primal/scene.html"
            onError={() => setStage("failed")}
          />
          {stage === "ready" ? null : (
            <div className="facility__stage-fallback">
              <p className="facility__caption">
                {stage === "failed" ? t("facility.primal.previewFailed") : t("facility.primal.previewLoading")}
              </p>
              <StaticSlots tiles={tiles} />
              <p className="facility__caption">{t("facility.primal.dragHint")}</p>
            </div>
          )}
        </div>
        <div className="facility__stage-foot">
          <Button onClick={() => { setStage("loading"); setScene(null); setFocus(null); setReload((n) => n + 1); }}>{t("facility.primal.resetView")}</Button>
          {/* 动画循环（slay_dehaka_ui.py:822-833）与幼体↔巨兽（:835-842）：Kivy 也是视图状态，不发 primal_edit。 */}
          {scene && scene.clips.length ? (
            <Button data-clip={scene.clip} onClick={() => postToStage({ op: "cycle_clip" })}>
              {L(lang, "动画", "Animation") + " · " + wordOf(CLIP_NAMES, scene.clip, lang)}
            </Button>
          ) : null}
          {scene && scene.stages.length > 1 ? (
            <Button data-stage={scene.stage} onClick={() => postToStage({ op: "cycle_stage" })}>
              {L(lang, "阶段", "Stage") + " · " + wordOf(STAGE_NAMES, scene.stage, lang)}
            </Button>
          ) : null}
          <Button disabled={locked || !view?.dirty} onClick={() => edit("save")}>{t("facility.primal.save")}</Button>
          <Button disabled={locked || !view?.dirty} onClick={() => edit("discard")}>{t("facility.primal.discard")}</Button>
          {view?.dirty ? <span className="facility__caption">{t("facility.primal.unsaved")}</span> : null}
        </div>
        {units.length > 1 ? (
          <label className="facility__picker">
            <span>{fillNodes(t("facility.primal.picker"), units.length)}</span>
            {/* 换单位把基因页归零（slay_dehaka_ui.py:638 的 gene_page=0）。 */}
            <select value={unit?.id ?? ""} onChange={(event) => { setPicked(event.target.value); setGenePage(0); setFocus(null); }}>
              {units.map((row) => (
                <option key={row.id} value={row.id}>{row.name}{row.unlocked ? "" : t("facility.primal.pickerLocked")}</option>
              ))}
            </select>
          </label>
        ) : null}
        {unit ? (
          <p className="facility__caption">
            {fillNodes(t("facility.primal.coreLine"), unit.core.name, unit.core.description, unit.used,
              money(unit.cost), unit.expressions.map((key) => named(EXPRESSION_NAMES, key)).join(" / "))}
          </p>
        ) : null}
        {view?.message ? <p className="facility__message">{view.message}</p> : null}
      </SectionCard>

      <SectionCard
        title={t("facility.primal.slotsTitle")}
        note={view
          ? fill(t("facility.primal.slotsNote"), view.used ?? 0, view.limit ?? 0, view.capacity ?? 0)
          : fill(t("facility.primal.slotsNoteFallback"), tiles.length)}
      >
        {view ? (
          <>
            {/* 器官分层（slay_dehaka_ui.py:232-234 三个按钮、:694-698 select_layer）：纯界面状态，不发动作。 */}
            <div className="facility__layers" role="group" aria-label={L(lang, "器官分层", "Organ layer")}>
              {LAYERS.map((row) => (
                <Button
                  key={row.key}
                  data-layer={row.key}
                  className={layer === row.key ? "facility__layer facility__layer--on" : "facility__layer"}
                  disabled={locked}
                  onClick={() => setLayer(row.key)}
                >
                  {L(lang, row.zh, row.en)}
                </Button>
              ))}
            </div>
            <div className="facility__slots" role="group" aria-label={t("facility.primal.slotsTitle")}>
              {tiles.map((tile) => (
                <button
                  key={tile.id}
                  type="button"
                  className={slotClass(tile)}
                  data-slot={tile.id}
                  data-module={tile.module || undefined}
                  disabled={locked || !unit?.unlocked}
                  draggable={!locked && Boolean(unit?.unlocked) && Boolean(tile.module)}
                  onClick={() => { setFocus({ kind: "organ", slot: tile.id }); equip(tile); }}
                  onContextMenu={(event) => { event.preventDefault(); clearSlot(tile); }}
                  onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; }}
                  onDrop={(event) => dropOn(event, tile)}
                  onDragStart={(event) => { if (tile.module) startDrag(event, tile.module, { slot: tile.id }); }}
                  onDragEnd={() => setDrag(null)}
                  {...tip.bind(slotTip(tile))}
                >
                  <span className="facility__slot-name">{tile.module ? moduleName(tile.module) : t("facility.emptySlot")}</span>
                  <span className="facility__slot-title">
                    {tile.zone ? `${named(ZONE_NAMES, tile.zone)} · ${tile.name}` : tile.name}
                  </span>
                </button>
              ))}
            </div>
            {notice ? <p className="facility__message facility__notice" role="status">{notice}</p> : null}
            <p className="facility__caption">
              {selected ? fill(t("facility.primal.pickHint"), selected.name) : t("facility.primal.pickHintEmpty")}
            </p>
            <p className="facility__caption">
              {L(lang,
                "拖动背包模块到兼容槽位；拖已装模块换槽；拖回背包或右键槽位卸下。",
                "Drag a module onto a compatible slot; drag an equipped one to move it; drag it back to the bag or right-click to remove it.")}
            </p>
            {/* 背包本身是落点 = Kivy finish_drop 的 inventory 分支（:546-547）：拖回来就卸下。 */}
            <ul
              className="facility__inventory"
              onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; }}
              onDrop={dropOnInventory}
            >
              {inventory.map((module) => (
                // tooltip 挂在行上而不是按钮上：用完的模块按钮是 disabled，Chrome 不对它派发鼠标事件，
                // 挂按钮上就永远弹不出来（Kivy 的 tile 是可悬停的自绘控件，没有这个限制）。
                <li key={module.id} {...tip.bind(moduleTip(module))}>
                  <button
                    type="button"
                    className={module.id === choice ? "facility__inv facility__inv--on" : "facility__inv"}
                    data-module={module.id}
                    disabled={module.spare <= 0 || locked}
                    draggable={!locked && module.spare > 0}
                    onClick={() => setChoice((current) => (current === module.id ? null : module.id))}
                    onDragStart={(event) => startDrag(event, module.id)}
                    onDragEnd={() => setDrag(null)}
                  >
                    <b>{module.name}</b>
                    <em>
                      {fillNodes(t("facility.primal.moduleMeta"), named(KIND_NAMES, module.kind), module.cost, module.count, module.spare)}
                      {module.kind === "gene"
                        ? fill(t("facility.primal.geneCost"), money(module.dominantCost), money(module.recessiveCost))
                        : ""}
                    </em>
                  </button>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <Empty text={t("facility.primal.awaitingSnapshot")} />
        )}
        {tip.card}
      </SectionCard>

      <SectionCard
        title={t("facility.primal.genesTitle")}
        note={fill(t("facility.primal.genesNote"), dominant, genes.length - dominant)
          + (locked ? t("facility.primal.genesReadOnly") : "")}
      >
        {unit ? (
          <>
            <ul className="facility__genes">
              {/* 核心基因块 dna:0：固定不可替换（slay_dehaka_ui.py:386-388 的说明、:382 不兼容、:553-555 落点拒绝）。 */}
              <li
                className="facility__gene facility__gene--core"
                data-gene-core=""
                onDragOver={(event) => event.preventDefault()}
                onDrop={dropOnCore}
                {...tip.bind(
                  <>
                    <b>{unit.core.name}</b>{"\n"}{unit.core.description}
                    {"\n"}{L(lang, "核心基因固定，不能替换。", "The core gene is fixed and cannot be replaced.")}
                  </>,
                )}
              >
                核心 · {unit.core.name}
              </li>
              {pageEntries.map(({ gene, index }) => (
                <li
                  key={`${gene.module}-${index}`}
                  className={geneClass(index) + (focus?.kind === "gene" && focus.index === index ? " facility__gene--focus" : "")}
                  data-gene={index}
                  draggable={!locked && unit.unlocked}
                  onDragStart={(event) => startDrag(event, gene.module, { gene: index })}
                  onDragEnd={() => setDrag(null)}
                  onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; }}
                  onDrop={(event) => dropOnGene(event, index)}
                  onContextMenu={(event) => { event.preventDefault(); removeGene(index); }}
                >
                  <button
                    type="button"
                    className="facility__gene-name facility__gene-pick"
                    data-gene-pick={index}
                    onClick={() => setFocus({ kind: "gene", index })}
                  >
                    {index + 1} · {moduleName(gene.module)}
                  </button>
                  {unit.expressions.map((expression) => (
                    <button
                      key={expression}
                      type="button"
                      className={gene.expression === expression ? "facility__gene-expr facility__gene-expr--on" : "facility__gene-expr"}
                      data-expression={expression}
                      disabled={locked || !unit.unlocked}
                      onClick={() => setGeneExpression(index, expression)}
                    >
                      {named(EXPRESSION_NAMES, expression)}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="facility__gene-remove"
                    disabled={locked || !unit.unlocked}
                    onClick={() => removeGene(index)}
                  >
                    {L(lang, "卸下", "Remove")}
                  </button>
                </li>
              ))}
              {/* 基因添加区 gene:add（:390-392 的说明、:790-795 的追加、:518-519 的「移到末尾」）。 */}
              <li
                className="facility__gene facility__gene--add"
                data-gene-add=""
                onDragOver={(event) => event.preventDefault()}
                onDrop={dropOnAdd}
              >
                {L(lang, "添加基因", "Add gene")}
              </li>
            </ul>
            {/* 分页（:923-928）：一页 12 条，只有超过一页才出现。 */}
            {pageCount > 1 ? (
              <div className="facility__stage-foot">
                <Button disabled={locked || page <= 0} onClick={() => setGenePage(page - 1)}>{L(lang, "上一页", "Previous")}</Button>
                <Button disabled={locked || page >= pageCount - 1} onClick={() => setGenePage(page + 1)}>{L(lang, "下一页", "Next")}</Button>
                <span className="facility__caption">{`${page + 1} / ${pageCount}`}</span>
              </div>
            ) : null}
            <p className="facility__caption">
              {L(lang,
                "拖动链段换位；拖回背包或右键卸下；点显隐按钮切换表达。",
                "Drag a strand to reorder; drag it back to the bag or right-click to remove; click an expression button to switch.")}
            </p>
          </>
        ) : (
          <Empty text={view ? t("facility.primal.noGenes") : t("facility.primal.noFrame")} />
        )}
        {unit?.bonuses ? <p className="facility__caption">{fillNodes(t("facility.primal.bonuses"), unit.bonuses)}</p> : null}
        {unit?.special_bonuses.length ? (
          <ul className="facility__mods">
            {unit.special_bonuses.map((bonus, index) => (
              <li key={`${bonus.name}-${index}`}><b>{bonus.name}</b>：{bonus.text}</li>
            ))}
          </ul>
        ) : null}
        {unit?.recessive_bonuses.length ? (
          <ul className="facility__mods">
            {unit.recessive_bonuses.map((bonus, index) => (
              <li key={`${bonus.name}-${index}`}><b>{bonus.name}</b>{fillNodes(t("facility.primal.recessiveBonus"), bonus.text)}</li>
            ))}
          </ul>
        ) : null}
        {unit?.core.traits.length ? (
          <p className="facility__caption">
            {fillNodes(t("facility.primal.nativeTraits"), unit.core.traits.map((trait) => trait.name).join(t("facility.primal.listSep")))}
          </p>
        ) : null}
      </SectionCard>
    </>
  );
}

function StaticSlots({ tiles }: { tiles: PrimalSlot[] }) {
  return (
    <ul className="facility__slots facility__slots--static">
      {tiles.map((tile) => (
        <li key={tile.id} className="facility__slot facility__slot--empty">
          <span className="facility__slot-name">{tile.name}</span>
          <span className="facility__slot-title">{tile.zone ? named(ZONE_NAMES, tile.zone) : t("facility.primal.slotLabel")}</span>
        </li>
      ))}
    </ul>
  );
}
