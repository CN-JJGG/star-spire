import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AssetImage } from "../../ui";
import { previewCommander, previewFacilityFrame } from "../../dev/commanderPreview";
import { useSession } from "../../session/client";
import { frames, useConnected, useLatest, useWallet } from "../../session/store";
import { rankColor, Button, Chip, CommanderScreen, EmptyState, Meter, Reveal, Stat, Wallet } from "../../ui/commander";
import { SUPPLY_ICON } from "./bits";
import { CorePlate } from "./CorePlate";
import { Genome } from "./Genome";
import { Market } from "./Market";
import type { PrimalScene } from "../../stage3d/messages";
import { Preview, type PreviewCommand, type PreviewHover } from "./Preview";
import { previewPrimalFrame } from "./previewFrame";
import { Roster } from "./Roster";
import { Tabs } from "./Tabs";
import { CYCLE_MIME, type DragCycle, type EditArgs, type Tab } from "./types";

/** 行 883-889 —— 动作名 → 中文（SetClip 的 switch）。 */
const CLIP_LABEL: Record<string, string> = { Idle: "待机", Walk: "移动", Attack: "攻击", Birth: "出生", Death: "死亡" };

/** Facility.cs:110 —— Guid.NewGuid().ToString("N") 的等价物。 */
function newVisit(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID().replace(/-/g, "");
  }
  return Date.now().toString(16) + Math.random().toString(16).slice(2, 10);
}

export default function PrimalScreen() {
  const { send } = useSession();
  const connected = useConnected();
  const sessionPrimal = useLatest("primal");
  const sessionFacility = useLatest("facility");
  // ?commander=dehaka 时用样本帧顶掉会话帧（预览用，见 dev/commanderPreview.ts）。
  const facilityFrame = previewFacilityFrame(previewCommander()) ?? sessionFacility;
  const errorFrame = useLatest("primal_error");
  const visit = useMemo(newVisit, []);
  // 出图用：?commander=dehaka 时用样本帧顶掉会话帧（见 previewFrame.ts）；visit 仍是本屏自己生成的那一个。
  const previewPrimal = previewPrimalFrame();
  const primalFrame = useMemo(
    () => (previewPrimal ? { ...previewPrimal, visit } : sessionPrimal),
    [previewPrimal, visit, sessionPrimal],
  );

  const [tab, setTab] = useState<Tab>("organ");
  const [unitId, setUnitId] = useState("");
  const [slotId, setSlotId] = useState("");
  const [gene, setGene] = useState(-1);
  const [expression, setExpression] = useState("");
  const [layer, setLayer] = useState("all");
  const [stage, setStage] = useState("young");
  const [hoverKey, setHoverKey] = useState("");
  const [onlyUnlocked, setOnlyUnlocked] = useState(false);
  const [onlySpare, setOnlySpare] = useState(false);
  const [focusModel, setFocusModel] = useState(false);
  const [autoSpin, setAutoSpin] = useState(false);
  const [busy, setBusy] = useState(false);
  // 行 121-122 —— Enter() 的初始反馈
  const [feedback, setFeedback] = useState("正在读取原始部队…");
  const [clips, setClips] = useState<string[]>([]);
  const [clipIndex, setClipIndex] = useState(0);
  const [cmd, setCmd] = useState<PreviewCommand | null>(null);
  const [hover, setHover] = useState<PreviewHover | null>(null);
  const [size, setSize] = useState({ w: 1280, h: 800 });

  const root = useRef<HTMLDivElement>(null);
  const inspector = useRef<HTMLDivElement>(null);
  const seq = useRef(0);
  const hoverSeq = useRef(0);
  const scrollTop = () => inspector.current?.scrollTo({ top: 0 });

  // 行 287-313 RefreshLayout 的输入：腔体的实际宽高
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const r = { width: el.clientWidth, height: el.clientHeight };
      setSize({ w: r.width, h: r.height });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Facility.cs:108-113 —— 进腔发 primal_open，离腔发 primal_close
  useEffect(() => {
    if (!connected) return;
    send({ action: "primal_open", visit });
    return () => {
      if (frames.getSnapshot().connected) send({ action: "primal_close", visit });
    };
  }, [connected, send, visit]);

  // 行 142-157 Apply(snapshot)
  useEffect(() => {
    if (!primalFrame || primalFrame.visit !== visit) return;
    setBusy(false);
    const list = primalFrame.units ?? [];
    setUnitId((prev) => (list.some((u) => u.id === prev) ? prev : list.find((u) => u.unlocked)?.id ?? ""));
    setFeedback(
      primalFrame.message ||
        "改造自动保存 · 器官拖回背包或右键卸下",
    );
  }, [primalFrame, visit]);

  // 行 126-132 Report(error)
  useEffect(() => {
    if (!errorFrame || errorFrame.visit !== visit) return;
    setBusy(false);
    setFeedback(errorFrame.message);
  }, [errorFrame, visit]);

  const ready = !!primalFrame && primalFrame.visit === visit;
  const state = ready && primalFrame ? primalFrame : null;
  const unit = state ? state.units.find((u) => u.id === unitId) ?? null : null;
  const dirty = state?.dirty ?? false;
  // 行 134-140 SetMarket：running 由 facility 帧带（session.py:546），只认德哈卡那一帧
  const running = facilityFrame?.commander === "dehaka" ? !!facilityFrame.running : false;
  const credits = useWallet()?.credits ?? (facilityFrame?.commander === "dehaka" ? facilityFrame.credits : null);
  // 行 114 —— Editable = !running && !busy && 单位已解锁
  const editable = !!unit && unit.unlocked && !running && !busy;

  // 行 645-648 —— 越界下标回落；行 556 —— 槽位回落到第一个
  const expressions = unit?.expressions ?? [];
  const expr = expressions.includes(expression) ? expression : expressions[0] ?? "";
  const genes = unit?.genes ?? [];
  const geneIndex = gene >= genes.length ? genes.length - 1 : gene;
  const slots = unit?.slots ?? [];
  const activeSlotId = slots.some((s) => s.id === slotId) ? slotId : slots.find(s => !s.module && s.choices.some(id => (state?.inventory[id]?.spare ?? 0) > 0))?.id ?? slots[0]?.id ?? "";

  const pushCmd = useCallback((op: string, value?: string | null) => {
    seq.current += 1;
    setCmd({ op, value: value ?? null, seq: seq.current });
  }, []);
  const [focusOrgan, setFocusOrgan] = useState("");
  const [dragOrgan, setDragOrgan] = useState<DragCycle | null>(null);
  const [allOrgans, setAllOrgans] = useState(true);
  const [categories, setCategories] = useState<string[] | null>(null);
  useEffect(() => { setFocusOrgan(""); setDragOrgan(null); }, [tab, unitId, state, categories, allOrgans]);
  const organTargets = (d: DragCycle) => {
    if (tab !== "organ" || !state || !editable || !d || d.gene !== -1) return [];
    const m = state.inventory[d.module];
    const source = slots.find(s => s.id === d.slot);
    if (!m || m.kind !== "organ" || (d.slot ? source?.module !== d.module : !m.spare)) return [];
    const free = Math.min(state.capacity - state.used, state.limit - slots.reduce((n,s) => n + (state.inventory[s.module]?.cost ?? 0), 0));
    return slots.filter(s => s !== source && s.choices.includes(d.module) &&
      (source ? !s.module || source.choices.includes(s.module) :
       s.module !== d.module && m.cost <= free + (state.inventory[s.module]?.cost ?? 0))).map(s => s.id);
  };
  const targets = dragOrgan || focusOrgan ? organTargets(dragOrgan ?? { module: focusOrgan, slot: null, gene: -1 }) : null;
  const pushHover = useCallback((slot: string, index = -1) => {
    hoverSeq.current += 1;
    setHover({ slot, index, seq: hoverSeq.current });
  }, []);

  // 行 321-329 Change(op, ...)
  const change = useCallback(
    (op: string, args: EditArgs = {}) => {
      if (busy || running || !ready) return;
      if (op === "organ" && args.slot) setSlotId(args.slot);
      if (op === "move" && args.target != null) setGene(args.target);
      setBusy(true);
      void send({
        action: "primal_edit",
        visit,
        op,
        unit: unitId,
        module: args.module ?? null,
        slot: args.slot ?? null,
        index: args.index ?? -1,
        target: args.target ?? -1,
        targetSlot: args.targetSlot ?? null,
        expression: args.expr ?? null,
      }).catch(() => { setBusy(false); setFeedback("未收到保存确认，请检查连接并重新进入进化腔。"); });
    },
    [busy, running, ready, send, visit, unitId],
  );

  function onOrgan(action: string, slot: string, d?: DragCycle) {
    if (action !== "start") { setDragOrgan(null); setFocusOrgan(""); }
    if (!editable || tab !== "organ") return;
    const source = slots.find(s => s.id === slot);
    if (action === "unload" && source?.module) change("organ", { slot });
    if (!d || d.gene !== -1) return;
    if (action === "start") setDragOrgan(d);
    if (action !== "drop" || !organTargets(d).includes(slot)) return;
    if (d.slot) change("swap", { module: d.module, slot: d.slot, targetSlot: slot });
    else change("organ", { module: d.module, slot });
  }

  // 行 264-270 SelectUnit
  const selectUnit = useCallback(
    (id: string) => {
      if (id === unitId) return;
      setUnitId(id);
      setSlotId("");
      setGene(-1);
      setClipIndex(0);
      setStage("young");
      setLayer("all");
      setHoverKey("");
      scrollTop();
    },
    [unitId],
  );

  // 行 272-276 ChangeTab
  const changeTab = useCallback((next: Tab) => {
    setTab(next);
    setFocusModel(false);
    setHoverKey("");
    scrollTop();
  }, []);

  // PrimalPreview 的四个事件（行 90-112）
  const onModel = useCallback(
    (names: string[]) => {
      setClips(names);
      const idx = Math.max(0, names.indexOf("Idle"));
      setClipIndex(idx);
      if (names.length) pushCmd("clip", names[idx]);
      if (autoSpin) pushCmd("spin", "on");
    },
    [autoSpin, pushCmd],
  );
  const onPick = useCallback(
    (slot: string, index: number) => {
      if (!ready) return;
      if (tab === "gene") setGene(index);
      else if (slot && unit?.slots.some((s) => s.id === slot)) { setSlotId(slot); setAllOrgans(false); }
    },
    [ready, tab, unit],
  );
  const onPreviewHover = useCallback(
    (slot: string, index: number) => {
      const next = tab === "gene" ? (index >= -2 ? "gene:" + index : "") : slot ? "slot:" + slot : "";
      setHoverKey(next);
    },
    [tab],
  );
  const onError = useCallback((message: string) => {
    setFeedback(message);
  }, []);

  // 行 392-535 —— DrawEditor 末尾交给 3D 的场景配置（字段名照 C# 匿名对象）
  const previewConfig = useMemo(() => {
    if (!unit || !state) return null;
    return {
      unit: unit.id,
      stage: stage as PrimalScene["stage"],
      layer: layer as PrimalScene["layer"],
      mode: tab as PrimalScene["mode"],
      slot: activeSlotId,
      index: geneIndex,
      core: unit.core.name,
      slots: unit.slots.map((s) => ({
        id: s.id,
        anchor: s.anchor,
        zone: s.zone,
        name: s.name,
        module: s.module, editable, rank: rankColor(state.inventory[s.module]?.quality ?? 1),
        filled: s.module !== "",
        icon: s.module ? state.inventory[s.module]?.icon ?? "" : "",
      })),
      visuals: unit.slots.map((s) => s.module).filter((m) => m.length > 0),
      genes: unit.genes.map((e) => ({
        module: e.module,
        expression: e.expression,
        quality: state.inventory[e.module]?.quality ?? 1,
        name: state.inventory[e.module]?.name ?? "",
        icon: state.inventory[e.module]?.icon ?? "",
      })),
    };
  }, [unit, state, stage, layer, tab, activeSlotId, geneIndex, editable]);

  // 行 287-313 —— 全部按窗口尺寸算
  const wide = size.w >= 1120;
  const compact = size.w < 820;
  const market = tab === "market";
  const showRoster = wide && !market; // 行 295-296
  const showSpecimen = !market && (!compact || focusModel); // 行 303
  const showEditor = !market && (!compact || !focusModel); // 行 304

  const clipName = clips[clipIndex] ?? "";
  const clipLabel = clips.length === 0 ? "无可切换动作" : "动作 · " + (CLIP_LABEL[clipName] ?? clipName);
  const layerLabel = layer === "internal" ? "体内组织" : layer === "external" ? "体外组织" : "全部组织";
  const dot = busy ? "var(--ck-accent)" : !ready ? "var(--ck-fg-mute)" : dirty ? "var(--ck-gold)" : "var(--ck-ok)"; // 行 128-131 / 324
  const used = ready && state ? state.used : null;
  const capacity = ready && state ? state.capacity : null;

  return (
    <CommanderScreen
      id="dehaka"
      dataScreen="primal"
      raw
      banner={null}
    >
      <div className="pm-root" ref={root}>
        <header className="pm-header">
          <h1>原始进化腔</h1>
        <Reveal index={0}>
          <Tabs
            tab={tab}
            onTab={changeTab}
            units={state?.units ?? []}
            unitId={unitId}
            onUnit={selectUnit}
            wide={wide}
            compact={compact}
            focusModel={focusModel}
            onToggleSpecimen={() => setFocusModel((v) => !v)}
          />
        </Reveal>
          <div className="pm-balances">
            <div className="pm-capacity">
              <AssetImage path={SUPPLY_ICON} width={18} height={18} />
              <Stat label="全军容量" value={used === null || capacity === null ? "—" : used + " / " + capacity} />
              <Meter value={used ?? 0} max={Math.max(1, capacity ?? 1)} label="全军器官容量" />
            </div>
            <Wallet label="军费" value={credits ?? "—"} />
          </div>
        </header>

        {/* 行 149-202 —— 活体：孢子囊 / 培养囊 / 螺旋；科技页整块铺开 */}
        <div className="pm-stage"
          onDragStart={e => {
            if (tab !== "organ") return;
            const raw = e.dataTransfer.getData(CYCLE_MIME);
            if (raw) onOrgan("start", "", JSON.parse(raw));
          }}
          onDragEnd={() => onOrgan("end", "")}
          onDrop={() => onOrgan("end", "")} data-roster={showRoster} data-compact={compact ? "true" : undefined} data-market={market ? "true" : undefined}>
          {showRoster ? (
            <Reveal index={1} className="pm-pods">
              <Roster
                units={state?.units ?? []}
                unitId={unitId}
                onlyUnlocked={onlyUnlocked}
                onToggleFilter={() => setOnlyUnlocked((v) => !v)}
                onSelect={selectUnit}
              />
            </Reveal>
          ) : null}

          {/* 行 165-190 —— 中央培养囊 + 核心谱系 */}
          {showSpecimen ? (
            <Reveal index={2} className="pm-sac">
              <div className="pm-sac-vessel">
                <div className="pm-sac-head">
                  <span className="pm-sac-name">{unit?.name ?? "—"}</span>
                  {/* 行 174 —— 形态标签 */}
                  {unit?.id === "AP_DH_DehakaCoop" && tab === "organ" ? (
                    <Chip tone="accent">{stage === "young" ? "幼体" : "巨兽"}</Chip>
                  ) : null}
                  {/* 行 169-171 —— 状态徽章 */}
                  <span style={{ marginLeft: "auto" }}>
                    <Chip tone={unit?.unlocked ? "ok" : "gold"}>
                      {unit?.unlocked ? "可改造" : "仅预览"}
                    </Chip>
                  </span>
                </div>

                {/* 行 177-181 —— 视口：标本装在骨肋里 */}
                <div className="pm-sac-view">
                  <Preview
                    config={previewConfig}
                    visible={showSpecimen}
                    command={cmd}
                    targets={targets} onOrgan={onOrgan}
                    hover={hover}
                    onModel={onModel}
                    onPick={onPick}
                    onHover={onPreviewHover}
                    onError={onError}
                  />
                </div>

                {/* 行 184-188 —— 视角常显；行 517 —— 旋转/动作/形态/组织只在器官页 */}
                <div className="pm-sac-tools">
                  <Button size="sm" onClick={() => pushCmd("reset")}>
                    复位视角
                  </Button>
                  {tab === "organ" ? (
                    <>
                      <Button
                        size="sm"
                        variant={autoSpin ? "primary" : "default"}
                        onClick={() => {
                          const next = !autoSpin;
                          setAutoSpin(next);
                          pushCmd("spin", next ? "on" : "off");
                        }}
                      >
                        {autoSpin ? "旋转 · 开" : "旋转 · 关"}
                      </Button>
                      <Button
                        size="sm"
                        disabled={clips.length <= 1}
                        onClick={() => {
                          if (!clips.length) return;
                          const next = (clipIndex + 1) % clips.length;
                          setClipIndex(next);
                          pushCmd("clip", clips[next]);
                        }}
                      >
                        {clipLabel}
                      </Button>
                      {unit?.id === "AP_DH_DehakaCoop" ? (
                        <Button size="sm" onClick={() => setStage((v) => (v === "young" ? "mammoth" : "young"))}>
                          {"形态 · " + (stage === "young" ? "幼体" : "巨兽")}
                        </Button>
                      ) : null}
                      <Button
                        size="sm"
                        onClick={() => setLayer((v) => (v === "all" ? "internal" : v === "internal" ? "external" : "all"))}
                      >
                        {layerLabel}
                      </Button>
                    </>
                  ) : null}
                </div>
              </div>
              {tab === "organ" && slots.map(s => {
                const m = state?.inventory[s.module];
                return m && hoverKey === "slot:" + s.id ? (
                  <div className="pm-node-effect" key={s.id}><strong>{m.name}</strong>　{m.description}</div>
                ) : null;
              })}
              {state && unit ? <CorePlate state={state} unit={unit} /> : null}
            </Reveal>
          ) : null}

          {/* 行 193-196 —— 右翼螺旋 */}
          {showEditor ? (
            <Reveal index={3} className="pm-helix">
              <div className="pm-helix-scroll" ref={inspector} style={{ pointerEvents: busy ? "none" : undefined }}>
                {state && unit ? (
                  <Genome
                    state={state}
                    unit={unit}
                    tab={tab === "gene" ? "gene" : "organ"}
                    slotId={activeSlotId}
                    gene={geneIndex}
                    expression={expr}
                    targets={targets} onOrgan={onOrgan} onFocusOrgan={setFocusOrgan}
                    allOrgans={allOrgans} setAllOrgans={setAllOrgans}
                    categories={categories} setCategories={setCategories}
                    hoverKey={hoverKey}
                    onlySpare={onlySpare}
                    editable={editable}
                    onSelectSlot={(id) => { setSlotId(id); setAllOrgans(false); }}
                    onSelectGene={(index, e) => {
                      setGene(index);
                      setExpression(e);
                    }}
                    onSetExpression={(e) => setExpression(e)}
                    onHoverKey={setHoverKey}
                    onToggleOnlySpare={() => setOnlySpare((v) => !v)}
                    onPreviewHover={pushHover}
                    edit={change}
                  />
                ) : (
                  <EmptyState text={ready ? "没有可改造的原始单位。" : "正在读取原始部队…"} />
                )}
              </div>
            </Reveal>
          ) : null}

          {/* 行 199-202 —— 科技页 */}
          {market ? (
            <Reveal index={1} style={{ minHeight: 0, display: "flex" }}>
              <div className="pm-market">
                <div className="pm-helix-scroll">
                  <Market
                    facility={facilityFrame?.commander === "dehaka" ? facilityFrame : null}
                    running={running}
                    onBuy={(token) => send({ action: "facility_buy", token })}
                  />
                </div>
              </div>
            </Reveal>
          ) : null}
        </div>

        {/* 行 206-216 —— 心室条 */}
        <Reveal index={4}>
          <div className="pm-heart" data-dirty={dirty ? "true" : undefined}>
            <span className="pm-heart-dot" style={{ background: dot, color: dot }} aria-hidden="true" />
            <span className="pm-heart-text" role="status">{busy ? "正在保存改造…" : feedback}</span>
          </div>
        </Reveal>
      </div>
    </CommanderScreen>
  );
}
