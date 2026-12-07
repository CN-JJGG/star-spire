import { useEffect, useRef, useState, type DragEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Button } from "../../ui/Button";
import { Empty } from "../../ui/blocks";
import { Panel } from "../../ui/Panel";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import type { PrimalFrame, PrimalModule, PrimalSlot, PrimalUnit } from "../../protocol/events";
import type { PrimalExpression } from "../../protocol/actions";
import { t, useLang, type Key } from "../../i18n";
import { useTip } from "../route/Tip";
import { SectionCard, fill, fillNodes } from "./parts";
import "./primal-detail.css";
import "./primal-page.css";

/**
 * 原始进化腔（德哈卡分支）。
 * Kivy 源：slay_dehaka_ui.EvolutionEditor —— 独立 Popup（:176-179），三栏 20/48/32（:190、:216、:247），
 * 器官 / 基因两个页签（:249-255 select_kind），标题 18、六类槽位网格（行高 48、间距 7、列宽 62）、
 * 槽位标题条 10、工具提示 12、页脚 32、「显 X · 隐 Y」；SLOT_NAMES / ZONE_NAMES 照抄该文件头部常量。
 *
 * 版面：设施网格里只留一张入口卡（.primal-entry），点「进入进化腔」才挂全屏三栏页（PrimalPage，
 * 边框 fixed inset:0；Kivy 那个 Popup 是 97%×96%、上限 1440×940，见 :626）。布局数字与依据写在
 * primal-page.css；三栏里：左 = 单位名册（:190-215）、中 = 身份 + 3D 舞台 + 槽位/基因（:216-245）、
 * 右 = 器官/基因页签 + 背包 + 模块详情（:247-261）。舞台沿用上一轮锁定的 16:9 取景
 * （primal-detail.css 的 .primal-stage）。
 *
 * 帧字段来自 primal_chamber.PrimalChamber.snapshot（units/inventory/capacity/used/limit/dirty）
 * 加 actions/facility.py 的 visit/message；改造指令按 PrimalChamber.change 实际读的键发
 * primal_edit（op/unit/module/slot/index/targetSlot/target/expression）。槽位帧没到就显示等待，
 * 不拿占位数据顶替。
 * 3D：直接挂 /stage/primal/scene.html（Theme/Commanders/primal 的 three.js 页面，后端已配 /stage 路由），
 * 不重写渲染器；加载失败或 6 秒没 onload 就落到静态槽位网格，不白屏。
 * 交互照 slay_dehaka_ui.py（parity-gaps 1.11）：
 * - 页签 = select_kind（:646-651）：只切 self.kind，清掉选中模块与选中链段；器官页才显示分层按钮
 *   （:863-865）与动画/阶段按钮（:895-899）。
 * - 拖拽：on_touch_down/move/up（:89-128）+ drag_icon/finish_drop（:429-559）。背包模块放进兼容槽位发
 *   op=organ（stage_module :772-805）；已装模块拖到另一槽位发 op=swap（move_equipped :506-539）。
 * - 右键槽位 = clear_slot（:93-94, :807-812）：op=organ 不带 module → genetics.set_module(None, slot)，
 *   卸下并归还背包；仍是草稿，要「确认改造」才落盘（与 Kivy 的预览语义一致）。
 * - 落点不兼容只报原因、不发动作（:556-558「此模块不兼容该位置。」），判定用帧里的 slot.choices
 *   （primal_chamber.snapshot 用 genetics.compatible 算的，同一份规则）。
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
 * 模块详情面板照 slay_dehaka_ui.render_module_detail（:572-623）补在背包下面（Kivy 把
 * module_detail 接在 module_list 末尾，:947-949；间距 6、内边距 8）：
 * - 标题 16 accent（带「第N条 · 」前缀，:602）、说明 13（基因显性且选中条目时用 half_description，:604）、
 *   「持有 X · 已装配 Y · 可用 Z」12（:606）、「局内造价：…」12 accent（函数 module_cost_delta，:608）。
 * - 器官多一行「占用器官容量 N；每槽占用一件，卸下归还，同类效果叠加。」11（:614）。
 * - 按钮 12 / 高 34（:622-624）：已装链段 = 「卸下此条 · 归还背包」（:610-612），否则
 *   「替换选中基因」/「添加显性|隐性基因」/「装入选中槽」（:615-618）。
 * - 满员提示「显性/隐性已满（5/5）；可切换类型或先卸下一条。」11 并禁用按钮（:619-621），
 *   上限 5 条取自 slay_dehaka_genetics.py:24 GENE_EXPRESSION_LIMIT。
 * - 基因规则三选一（:589）：单位只给显性表达（gene_expressions 只返回 dominant）时是
 *   「族群首领和原始建筑…」，德哈卡本人（AP_DH_DehakaCoop）是隐性规则，其余各 5 条；
 *   判定只看帧里的 unit.expressions / unit.id，不另算一份规则。
 * 面板跟着当前页签与选中项走（Kivy self.kind + selected_module > 选中链段 > 选中槽位）：
 * 背包模块 > 选中链段 > 选中器官槽；模块 kind 与页签不符时只给一句提示（:600）。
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
/** 每种表达最多 5 条（slay_dehaka_genetics.py:24 GENE_EXPRESSION_LIMIT）。 */
const GENE_LIMIT = 5;
/** 器官分层三个按钮，caption 照 slay_dehaka_ui.py:232-234。 */
const LAYERS: { key: "all" | "internal" | "external"; zh: string; en: string }[] = [
  { key: "all", zh: "全部器官", en: "All organs" },
  { key: "internal", zh: "体内器官", en: "Internal organs" },
  { key: "external", zh: "体外器官", en: "External organs" },
];
/** 左栏名册的分组（slay_dehaka_ui.py:196-198 的 group_of）。 */
const ROSTER_GROUPS: { key: "troop" | "leader" | "building"; zh: string; en: string }[] = [
  { key: "troop", zh: "原始兵种", en: "Primal units" },
  { key: "leader", zh: "原始首领", en: "Primal leader" },
  { key: "building", zh: "建筑", en: "Structures" },
];
const rosterGroup = (unit: PrimalUnit) =>
  unit.id === "AP_DH_DehakaCoop" || unit.kind === "leader" ? "leader" : unit.kind === "building" ? "building" : "troop";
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

/**
 * 设施网格里的入口卡：进化腔本体不在这张卡里，点进去才是全屏页。
 * 卡上的数字取同一份帧（primal_open 在挂载时就发，与改造前的时机一致）；点开时页面自己再要一次。
 */
export function PrimalPanels({ locked }: { locked: boolean }) {
  const lang = useLang();
  useEffect(() => { send({ action: "primal_open" }); }, []);
  const [open, setOpen] = useState(false);
  const view = readPrimal(useSession().primal);
  const units = view?.units ?? [];
  const unit = units[0] ?? null;
  const genes = unit?.genes ?? [];
  const dominant = genes.filter((gene) => gene.expression === "dominant").length;
  return (
    <>
      <div className="primal-entry">
        <SectionCard
          title={t("facility.primal.title")}
          note={unit
            ? unit.name + " · " + (unit.unlocked ? t("facility.primal.unlocked") : t("facility.primal.locked"))
            : t("facility.primal.awaitingFrame")}
          actions={
            <Button variant="primary" data-primal-open="" onClick={() => setOpen(true)}>
              {L(lang, "进入进化腔", "Open chamber")}
            </Button>
          }
        >
          <p className="facility__caption">
            {view
              ? fill(t("facility.primal.slotsNote"), view.used ?? 0, view.limit ?? 0, view.capacity ?? 0)
                + " · " + fill(t("facility.primal.genesNote"), dominant, genes.length - dominant)
              : t("facility.primal.awaitingSnapshot")}
          </p>
          {view?.dirty ? <p className="facility__message">{t("facility.primal.unsaved")}</p> : null}
          <p className="facility__caption">
            {L(lang, "独立全屏三栏：单位名册 · 3D 舞台 · 器官与基因背包。",
               "Standalone three-column page: roster, 3D stage, organ and gene bags.")}
          </p>
        </SectionCard>
      </div>
      {open ? <PrimalPage locked={locked} onClose={() => setOpen(false)} /> : null}
    </>
  );
}

/**
 * 进化腔全屏页（Kivy 的 EvolutionEditor Popup）。三栏 20/48/32，尺寸见 primal-page.css。
 * 自足：自己发 primal_open，所以 App.tsx 若要把 ?screen=primal 接成基底屏，直接挂这个组件即可。
 */
export function PrimalPage({ locked, onClose }: { locked: boolean; onClose: () => void }) {
  const lang = useLang(); // 兼容性提示走双语，跟着语言切换重渲染。
  useEffect(() => { send({ action: "primal_open" }); }, []);
  const view = readPrimal(useSession().primal);
  const [kind, setKind] = useState<"organ" | "gene">("organ");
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
  /** 新基因的默认表达（Kivy gene_expression，:594-598 的显性/隐性按钮；未选条目时只是面板状态）。 */
  const [pendingExpression, setPendingExpression] = useState<string | null>(null);
  const [frameSeq, setFrameSeq] = useState(0);
  const stageFrame = useRef<HTMLIFrameElement | null>(null);
  const pageRef = useRef<HTMLElement | null>(null);

  const units = view?.units ?? [];
  const unit = units.find((row) => row.id === picked) ?? units[0] ?? null;
  const genes = unit?.genes ?? [];
  const dominant = genes.filter((gene) => gene.expression === "dominant").length;
  const inventory = Object.values(view?.inventory ?? {});
  const selected = choice ? view?.inventory[choice] ?? null : null;
  const moduleName = (id: string) => (id ? view?.inventory[id]?.name ?? id : "");
  const tip = useTip();

  // 弹窗即模态（Kivy 的 Popup）：Esc 只关这一页，别让下层 Sheet 把设施页一起收掉（捕获阶段先吃掉）。
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      onClose();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  // 打开即接管焦点（Kivy 的 ModalView 行为）；App 的焦点陷阱仍以 .sheet__body 为界。
  useEffect(() => { pageRef.current?.focus(); }, []);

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
        {tile.zone ? named(ZONE_NAMES, tile.zone) + " · " + tile.name : tile.name}
        {module ? "\n" + module.description : ""}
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
        {module.details ? "\n" + module.details : ""}
        {"\n"}{fill(t("facility.primal.moduleMeta"), named(KIND_NAMES, module.kind), module.cost, module.count, module.spare)}
        {module.kind === "gene"
          ? fill(t("facility.primal.geneCost"), money(module.dominantCost), money(module.recessiveCost))
          : ""}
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
   * mode 跟页签走（Kivy :860 set_mode(self.kind)），不跟选中项走。
   */
  const sceneState = unit ? {
    mode: kind,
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
        // 链段命中 = slot 空（-2 核心 / -1 新增 / >=0 链段）；器官地标才带 slot。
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

  /** 页签 = select_kind（slay_dehaka_ui.py:646-651）：切 kind、清掉选中模块与选中链段，不发动作。 */
  const selectKind = (next: "organ" | "gene") => {
    if (kind === next) return;
    setKind(next);
    setChoice(null);
    setFocus(null);
    setNotice(null);
    setPendingExpression(null);
  };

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
    setFocus({ kind: "gene", index: null });   // :690 卸下后回到 gene:add，详情面板不会停在旧条目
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
    return base + " " + (accepts(tile, drag.module) ? "facility__slot--drop" : "facility__slot--blocked");
  };

  /** 基因条目的可放/不可放（同一条 highlight 规则：基因槽位只认帧里 unit.choices 的基因，:78-87）。 */
  const geneClass = (index: number) => {
    const base = genes[index]?.expression === "recessive" ? "facility__gene facility__gene--recessive" : "facility__gene";
    if (!drag || locked || drag.gene === index) return base;
    return base + " " + (unit?.choices.includes(drag.module) ? "facility__gene--drop" : "facility__gene--blocked");
  };

  // 分页（Kivy gene_page_size=12、visible_gene_entries 的页夹取：:168、:362-366）。
  const pageCount = Math.max(1, Math.ceil(genes.length / GENE_PAGE_SIZE));
  const page = Math.min(Math.max(genePage, 0), pageCount - 1);
  const pageEntries = genes.map((gene, index) => ({ gene, index }))
    .slice(page * GENE_PAGE_SIZE, (page + 1) * GENE_PAGE_SIZE);

  /**
   * 模块详情（Kivy render_module_detail，:572-623）：标题 16 accent、说明 13、持有/已装配/可用 12、
   * 局内造价 12 accent、器官占用 11、按钮 12/高 34（条目间距 6 / 内边距 8，:947）。面板跟着选中项走：
   * 背包模块 > 选中链段 > 选中器官槽（Kivy selected_module > entry > slot_id）；模块 kind 与页签
   * 不符时只给一句提示（:600）。Kivy 的 self.kind 就是页签，这里直接用页签。
   */
  const bag = inventory.filter((module) => module.kind === kind);
  const bagModule = choice ? view?.inventory[choice] ?? null : null;
  const mode: "organ" | "gene" = kind;
  const entryIndex = kind === "gene" && focus?.kind === "gene" ? focus.index : null;
  const entry = entryIndex != null ? genes[entryIndex] ?? null : null;
  const focusedSlot = mode === "organ" && focus?.kind === "organ"
    ? tiles.find((tile) => tile.id === focus.slot) ?? null
    : null;
  const detailModule = bagModule
    ?? (entry ? view?.inventory[entry.module] ?? null : null)
    ?? (focusedSlot?.module ? view?.inventory[focusedSlot.module] ?? null : null);
  /** 选中条目用自己的表达；没选条目时用面板上选的默认表达（Kivy gene_expression，:594-598）。 */
  const detailExpression = entry ? entry.expression : asExpression(pendingExpression ?? unit?.expressions[0]);
  /** 只给显性表达 = 族群首领与原始建筑（slay_dehaka_genetics.py:101 dominant_only_genes）。 */
  const dominantOnly = Boolean(unit && unit.expressions.length === 1 && unit.expressions[0] === "dominant");
  const usageOf = (value: string) => (value === "dominant" ? dominant : genes.length - dominant);
  const replacing = Boolean(entry && bagModule);
  const fits = mode === "gene"
    ? Boolean(unit && detailModule && unit.choices.includes(detailModule.id))
    : Boolean(focusedSlot && detailModule && accepts(focusedSlot, detailModule.id));
  const full = mode === "gene" && !entry && usageOf(detailExpression) >= GENE_LIMIT;
  const detailCaption = replacing
    ? L(lang, "替换选中基因", "Replace the selected gene")
    : mode === "gene"
      ? L(lang, "添加" + named(EXPRESSION_NAMES, detailExpression) + "基因", "Add a " + named(EXPRESSION_NAMES, detailExpression) + " gene")
      : L(lang, "装入选中槽", "Equip into the selected slot");
  /** Kivy :620：不可编辑、可用 0、槽位缺失、不兼容、满员 —— 任一即禁用。 */
  const detailDisabled = locked || !unit?.unlocked || !detailModule || detailModule.kind !== mode
    || detailModule.spare <= 0 || !fits || full;
  const runDetail = () => {
    if (!detailModule || detailDisabled) return;
    setNotice(null);
    if (mode === "gene") {
      if (replacing && entryIndex != null) edit("replace", { module: detailModule.id, index: entryIndex });
      else edit("append", { module: detailModule.id, expression: asExpression(detailExpression) });
    } else if (focusedSlot) {
      edit("organ", { slot: focusedSlot.id, module: detailModule.id });
    }
  };
  const detail = unit ? (
    <div className="primal-detail" data-kind={mode}>
      {mode === "gene" ? (
        <>
          <p className="primal-detail__rule">
            {dominantOnly
              ? L(lang, "族群首领和原始建筑只装配显性基因，最多5条。", "Pack leaders and primal structures equip dominant genes only, 5 at most.")
              : unit.id === "AP_DH_DehakaCoop"
                ? L(lang, "德哈卡只装配隐性基因，每次升级随机激活一条，最多5条。", "Dehaka equips recessive genes only; each upgrade activates one at random, 5 at most.")
                : L(lang, "显性出厂生效；隐性经决斗激活，各最多5条。", "Dominant genes apply out of the box; recessive ones activate through duels, 5 of each at most.")}
          </p>
          <div className="primal-detail__expressions" role="group" aria-label={L(lang, "基因表达", "Gene expression")}>
            {unit.expressions.map((key) => (
              <Button
                key={key}
                data-expression={key}
                className={detailExpression === key ? "primal-detail__expr is-active" : "primal-detail__expr"}
                disabled={locked || !unit.unlocked}
                onClick={() => (entryIndex != null ? setGeneExpression(entryIndex, key) : setPendingExpression(key))}
              >
                {named(EXPRESSION_NAMES, key)}
              </Button>
            ))}
          </div>
        </>
      ) : null}
      {detailModule && detailModule.kind === mode ? (
        <>
          <p className="primal-detail__title">
            {(entry && entryIndex != null ? L(lang, "第" + (entryIndex + 1) + "条 · ", "#" + (entryIndex + 1) + " · ") : "") + detailModule.name}
          </p>
          <p className="primal-detail__desc">
            {(mode === "gene" && detailExpression === "dominant" ? detailModule.half : detailModule.description)
              + (detailModule.details ? "\n" + detailModule.details : "")}
          </p>
          <p>
            {L(lang,
              "持有 " + detailModule.count + " · 已装配 " + (detailModule.count - detailModule.spare) + " · 可用 " + detailModule.spare,
              "Owned " + detailModule.count + " · Equipped " + (detailModule.count - detailModule.spare) + " · Available " + detailModule.spare)}
          </p>
          <p className="primal-detail__cost">
            {L(lang, "局内造价：", "In-run cost: ")
              + money(detailExpression === "recessive" ? detailModule.recessiveCost : detailModule.dominantCost)
              + (mode === "gene" && detailExpression === "recessive" ? L(lang, "（隐性不加价）", " (recessive is free)") : "")}
          </p>
          {mode === "organ" ? (
            <p className="primal-detail__rule">
              {L(lang,
                "占用器官容量 " + detailModule.cost + "；每槽占用一件，卸下归还，同类效果叠加。",
                "Occupies " + detailModule.cost + " organ capacity; one item per slot, returned on removal, same-type effects stack.")}
            </p>
          ) : null}
          {entry && !bagModule ? (
            <Button
              className="primal-detail__action"
              disabled={locked || !unit.unlocked}
              onClick={() => { if (entryIndex != null) removeGene(entryIndex); }}
            >
              {L(lang, "卸下此条 · 归还背包", "Unequip this gene")}
            </Button>
          ) : (
            <>
              {full ? (
                <p className="primal-detail__rule">
                  {L(lang,
                    named(EXPRESSION_NAMES, detailExpression) + "已满（5/5）；可切换类型或先卸下一条。",
                    named(EXPRESSION_NAMES, detailExpression) + " genes are full (5/5); switch type or unequip one first.")}
                </p>
              ) : null}
              <Button className="primal-detail__action" disabled={detailDisabled} onClick={runDetail}>
                {detailCaption}
              </Button>
            </>
          )}
        </>
      ) : (
        <p className="primal-detail__desc">
          {mode === "gene"
            ? L(lang, "选择背包中的基因后，点击添加或拖入 DNA 可塑片段。", "Pick a gene from the bag, then add it or drag it onto the DNA strand.")
            : L(lang, "点击背包器官查看详情，或拖入兼容槽位。", "Click an organ in the bag to inspect it, or drag it into a compatible slot.")}
        </p>
      )}
    </div>
  ) : null;

  /** 背包列表（器官 / 基因页签各一份，Kivy :932-946 的 candidates 只取同 kind）。 */
  const bagList = (
    <ul
      className="facility__inventory"
      onDragOver={(event) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; }}
      onDrop={dropOnInventory}
    >
      {bag.map((module) => (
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
  );

  /** 器官槽位网格（Kivy slot_grid :903-922）。 */
  const slotGrid = (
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
            {tile.zone ? named(ZONE_NAMES, tile.zone) + " · " + tile.name : tile.name}
          </span>
        </button>
      ))}
    </div>
  );

  /** DNA 链段（Kivy :908-915 的基因槽位 + 添加区）。 */
  const geneList = (
    <ul className="facility__genes">
      {/* 核心基因块 dna:0：固定不可替换（slay_dehaka_ui.py:386-388 的说明、:382 不兼容、:553-555 落点拒绝）。 */}
      <li
        className="facility__gene facility__gene--core"
        data-gene-core=""
        onDragOver={(event) => event.preventDefault()}
        onDrop={dropOnCore}
        {...tip.bind(
          <>
            <b>{unit?.core.name}</b>{"\n"}{unit?.core.description}
            {"\n"}{L(lang, "核心基因固定，不能替换。", "The core gene is fixed and cannot be replaced.")}
          </>,
        )}
      >
        {fill(t("facility.primal.coreName"), unit?.core.name ?? "")}
      </li>
      {pageEntries.map(({ gene, index }) => (
        <li
          key={gene.module + "-" + index}
          className={geneClass(index) + (focus?.kind === "gene" && focus.index === index ? " facility__gene--focus" : "")}
          data-gene={index}
          draggable={!locked && Boolean(unit?.unlocked)}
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
          {(unit?.expressions ?? []).map((expression) => (
            <button
              key={expression}
              type="button"
              className={gene.expression === expression ? "facility__gene-expr facility__gene-expr--on" : "facility__gene-expr"}
              data-expression={expression}
              disabled={locked || !unit?.unlocked}
              onClick={() => setGeneExpression(index, expression)}
            >
              {named(EXPRESSION_NAMES, expression)}
            </button>
          ))}
          <button
            type="button"
            className="facility__gene-remove"
            disabled={locked || !unit?.unlocked}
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
        {/* 点一下 = Kivy 的 select_gene(None)（:392）：详情面板回到「添加」而不是「替换」。 */}
        <button
          type="button"
          className="facility__gene-name facility__gene-pick"
          data-gene-add-pick=""
          onClick={() => { setFocus({ kind: "gene", index: null }); setChoice(null); }}
        >
          {L(lang, "添加基因", "Add gene")}
        </button>
      </li>
    </ul>
  );

  /** 右栏底部的交互提示（原设施卡里的两行 hint；Kivy 只有 tooltip，这里留一份可发现性）。 */
  const hint = kind === "gene"
    ? L(lang, "拖动链段换位；拖回背包或右键卸下；点显隐按钮切换表达。",
        "Drag a strand to reorder; drag it back to the bag or right-click to remove; click an expression button to switch.")
    : selected
      ? fill(t("facility.primal.pickHint"), selected.name)
      : t("facility.primal.pickHintEmpty");

  const resetView = () => { setStage("loading"); setScene(null); setFocus(null); setReload((n) => n + 1); };
  const pickUnit = (id: string) => {
    setPicked(id); setGenePage(0); setFocus(null); setChoice(null); setPendingExpression(null);
  };

  // 挂到 body：≤1050px 时 facility.css:124 把网格变成滚动容器，position:fixed 的页会被它裁掉
  //（1024×600 实测：标题行、页脚整条不见，返回键点不到）；portal 之后版面只跟 viewport 走。
  return createPortal(
    <section
      className="primal-page"
      role="dialog"
      aria-modal="true"
      aria-label={t("facility.primal.title")}
      ref={pageRef}
      tabIndex={-1}
    >
      {/* 头行 26（slay_dehaka_ui.py:180-183）：标题 18（sc2-heading，高度压回 Kivy 的 26）、重置视角 110 宽；返回是本页新增。 */}
      <header className="primal-page__head">
        <h1 className="primal-page__title sc2-heading">{t("facility.primal.title")}</h1>
        <span className="primal-page__sub">
          {unit
            ? unit.name + " · " + (unit.unlocked ? t("facility.primal.unlocked") : t("facility.primal.locked"))
            : t("facility.primal.awaitingFrame")}
        </span>
        {view?.dirty ? <span className="primal-page__dirty">{t("facility.primal.unsaved")}</span> : null}
        <Button className="primal-page__reset" onClick={resetView}>{t("facility.primal.resetView")}</Button>
        <Button className="primal-page__back" data-primal-back="" onClick={onClose}>{L(lang, "返回", "Back")}</Button>
      </header>

      {/* 预算 50（:184-185、:866-870）与说明 14（:186-187）。 */}
      <p className="primal-page__budget">
        {fill(t("facility.primal.slotsNote"), view?.used ?? 0, view?.limit ?? 0, view?.capacity ?? 0)
          + " · " + fill(t("facility.primal.genesNote"), dominant, genes.length - dominant)
          + (locked ? t("facility.primal.genesReadOnly") : "")}
        {"\n"}
        {unit
          ? fill(t("facility.primal.coreLine"), unit.core.name, unit.core.description, unit.used,
              money(unit.cost), unit.expressions.map((key) => named(EXPRESSION_NAMES, key)).join(" / "))
          : t("facility.primal.awaitingFrame")}
      </p>
      <p className="primal-page__note">
        {L(lang, "更改先在本页预览；点击「确认改造」后才保存。已启动关卡的配置保持冻结。",
           "Changes are previewed here; nothing is saved until you confirm. Configuration is frozen while a mission runs.")}
      </p>

      <div className="primal-page__cols">
        {/* 左栏 20%：单位名册（:190-195）。 */}
        <Panel className="primal-page__col primal-page__left">
          <h2 className="primal-page__colTitle">{fill(t("facility.primal.picker"), units.length)}</h2>
          <div className="primal-page__roster slay-scroll">
            {ROSTER_GROUPS.map((group) => {
              const rows = units.filter((row) => rosterGroup(row) === group.key);
              if (!rows.length) return null;
              return (
                <div key={group.key}>
                  <p className="primal-page__groupTitle">{L(lang, group.zh, group.en) + " · " + rows.length}</p>
                  {rows.map((row) => (
                    <Button
                      key={row.id}
                      className="primal-page__unit"
                      data-unit={row.id}
                      variant={row.id === unit?.id ? "primary" : "default"}
                      disabled={!row.unlocked}
                      onClick={() => pickUnit(row.id)}
                    >
                      {row.name}{row.unlocked ? "" : t("facility.primal.pickerLocked")}
                    </Button>
                  ))}
                </div>
              );
            })}
          </div>
        </Panel>

        {/* 中栏 48%：身份 32 / 舞台 16:9 / 说明 14 / 分层 20 / 槽位或基因 / 分页（:216-245）。 */}
        <Panel className="primal-page__col primal-page__middle">
          <div className="primal-page__identity">
            <div className="primal-page__identityText">
              <b>{unit ? unit.name : t("facility.primal.awaitingFrame")}</b>
              <span>{unit ? fill(t("facility.primal.coreName"), unit.core.name) : ""}</span>
            </div>
            {/* 动画 / 阶段按钮在器官页才出现（:895-899）。 */}
            <div className="primal-page__previewControls">
              {scene && scene.clips.length && kind === "organ" ? (
                <Button data-clip={scene.clip} onClick={() => postToStage({ op: "cycle_clip" })}>
                  {wordOf(CLIP_NAMES, scene.clip, lang)}
                </Button>
              ) : null}
              {scene && scene.stages.length > 1 && kind === "organ" ? (
                <Button data-stage={scene.stage} onClick={() => postToStage({ op: "cycle_stage" })}>
                  {wordOf(STAGE_NAMES, scene.stage, lang)}
                </Button>
              ) : null}
            </div>
          </div>

          {/* 舞台：16:9 取景（primal-detail.css 的 .primal-stage），Kivy 是 82% 高的自由比例（:220）。 */}
          <div className="facility__stage primal-stage">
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
          <p className="primal-page__caption">
            {kind === "gene"
              ? L(lang, "DNA · 已装 " + genes.length + " 条 · 拖链段调整/卸下 · 空白处旋转",
                  "DNA · " + genes.length + " installed · drag a strand to reorder or remove")
              : t("facility.primal.dragHint")}
          </p>
          {kind === "organ" ? (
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
          ) : null}
          <div className={kind === "gene" ? "primal-page__center primal-page__center--gene slay-scroll" : "primal-page__center slay-scroll"}>
            {kind === "gene" ? geneList : slotGrid}
          </div>
          {kind === "gene" ? (
            <div className="primal-page__pager">
              <Button disabled={locked || page <= 0} onClick={() => setGenePage(page - 1)}>{L(lang, "上一页", "Previous")}</Button>
              <span className="primal-page__pageLabel">
                {fill(t("facility.primal.genesNote"), dominant, genes.length - dominant)
                  + (pageCount > 1 ? " · " + (page + 1) + " / " + pageCount : "")}
              </span>
              <Button disabled={locked || page >= pageCount - 1} onClick={() => setGenePage(page + 1)}>{L(lang, "下一页", "Next")}</Button>
            </div>
          ) : null}
        </Panel>

        {/* 右栏 32%：页签 42 / 背包标题 30 / 背包 + 模块详情（:247-261、:947-949）。 */}
        <Panel className="primal-page__col primal-page__right">
          <div className="primal-page__tabs" role="tablist">
            {(["organ", "gene"] as const).map((key) => (
              <Button
                key={key}
                role="tab"
                aria-selected={kind === key}
                data-kind={key}
                variant={kind === key ? "primary" : "default"}
                onClick={() => selectKind(key)}
              >
                {t(key === "organ" ? "facility.primal.kind.organ" : "facility.primal.kind.gene")}
              </Button>
            ))}
          </div>
          <h2 className="primal-page__colTitle">
            {L(lang, kind === "organ" ? "器官背包" : "基因背包", kind === "organ" ? "Organ bag" : "Gene bag")}
            {" · " + bag.length}
          </h2>
          <div className="primal-page__bag slay-scroll">
            {view ? (
              <>
                {bagList}
                {/* Kivy 把 module_detail 接在背包列表末尾（:947-949），这里同序。 */}
                {detail}
                {unit?.bonuses ? <p className="primal-detail__rule">{fillNodes(t("facility.primal.bonuses"), unit.bonuses)}</p> : null}
                {unit?.special_bonuses.length ? (
                  <ul className="facility__mods">
                    {unit.special_bonuses.map((bonus, index) => (
                      <li key={bonus.name + "-" + index}><b>{bonus.name}</b>：{bonus.text}</li>
                    ))}
                  </ul>
                ) : null}
                {unit?.recessive_bonuses.length ? (
                  <ul className="facility__mods">
                    {unit.recessive_bonuses.map((bonus, index) => (
                      <li key={"recessive-" + index}><b>{bonus.name}</b>{fillNodes(t("facility.primal.recessiveBonus"), bonus.text)}</li>
                    ))}
                  </ul>
                ) : null}
                {unit?.core.traits.length ? (
                  <p className="primal-detail__rule">
                    {fillNodes(t("facility.primal.nativeTraits"), unit.core.traits.map((trait) => trait.name).join(t("facility.primal.listSep")))}
                  </p>
                ) : null}
                <p className="primal-detail__rule">{hint}</p>
              </>
            ) : (
              <Empty text={t("facility.primal.awaitingSnapshot")} />
            )}
          </div>
        </Panel>
      </div>

      {/* 状态 20（:262-263、notify :814-816）。 */}
      <p className={notice ? "primal-page__status is-warn" : "primal-page__status"} role="status">
        {notice ?? (view?.message || L(lang, "当前显示已保存配置。", "Showing the saved configuration."))}
      </p>

      {/* 页脚 32（:264-270）：取消 / 确认改造，各占一半；两个按钮都关页（Kivy dismiss）。 */}
      <footer className="primal-page__foot">
        <Button
          disabled={locked || !view?.dirty}
          onClick={() => { edit("discard"); onClose(); }}
        >
          {t("facility.primal.discard")}
        </Button>
        <Button
          variant="primary"
          disabled={locked || !view?.dirty}
          onClick={() => { edit("save"); onClose(); }}
        >
          {t("facility.primal.save")}
        </Button>
      </footer>
      {tip.card}
    </section>,
    document.body,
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
