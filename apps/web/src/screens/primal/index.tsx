/**
 * 原始进化腔 —— PrimalChamber.xaml + PrimalChamber.xaml.cs 的移植总装。
 *
 * 帧：primal / primal_error（session.py:493-512）。
 * 动作：primal_open / primal_close / primal_edit（session.py:489-513）；
 *      科技页的购买复用 facility_buy（session.py:541-548，买完补发一帧 primal 刷新容量）。
 * 进出时机照 Facility.cs:108-113：进入时生成 visit 并发 primal_open，离开时发 primal_close 作废它。
 * 布局照 PrimalChamber.xaml:99-217（四行：遮幅 / 页签行 / Work 三列 / 底栏），
 * 窄窗与面板显隐照 PrimalChamber.xaml.cs:287-313 RefreshLayout。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CommandSkin } from "../../ui";
import { useSession } from "../../session/client";
import { useFrames, useLatest } from "../../session/store";
import { ACCENT, ChamberButton, JADE, Line, PrimalPrimary, QUIET, useScrollSkin } from "./bits";
import { Genome } from "./Genome";
import { Market } from "./Market";
import { Mast } from "./Mast";
import type { PrimalScene } from "../../stage3d/messages";
import { Preview, type PreviewCommand, type PreviewHover } from "./Preview";
import { Roster } from "./Roster";
import { Tabs } from "./Tabs";
import type { EditArgs, Tab } from "./types";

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
  const { connected } = useFrames();
  const primalFrame = useLatest("primal");
  const facilityFrame = useLatest("facility");
  const errorFrame = useLatest("primal_error");
  const visit = useMemo(newVisit, []);
  const scroll = useScrollSkin();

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

  // 行 287-313 RefreshLayout 的输入：ActualWidth / ActualHeight（含 xaml:99 的内边距，故取 border-box）
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const r = el.getBoundingClientRect();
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
      send({ action: "primal_close", visit });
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
        (primalFrame.dirty ? "有尚未保存的改造，请点击右下角确认生效。" : "基因与器官配置已同步"),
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
  // 行 134-140 SetMarket：running 由 facility 帧带（session.py:546）
  const running = facilityFrame?.commander === "dehaka" ? !!facilityFrame.running : false;
  const credits = facilityFrame?.commander === "dehaka" ? facilityFrame.credits : null;
  // 行 114 —— Editable = !running && !busy && 单位已解锁
  const editable = !!unit && unit.unlocked && !running && !busy;
  const canCommit = ready && dirty && !running && !busy; // 行 317

  // 行 645-648 —— 越界下标回落；行 556 —— 槽位回落到第一个
  const expressions = unit?.expressions ?? [];
  const expr = expressions.includes(expression) ? expression : expressions[0] ?? "";
  const genes = unit?.genes ?? [];
  const geneIndex = gene >= genes.length ? genes.length - 1 : gene;
  const slots = unit?.slots ?? [];
  const activeSlotId = slots.some((s) => s.id === slotId) ? slotId : slots[0]?.id ?? "";

  const pushCmd = useCallback((op: string, value?: string | null) => {
    seq.current += 1;
    setCmd({ op, value: value ?? null, seq: seq.current });
  }, []);
  const pushHover = useCallback((slot: string, index = -1) => {
    hoverSeq.current += 1;
    setHover({ slot, index, seq: hoverSeq.current });
  }, []);

  // 行 321-329 Change(op, ...)
  const change = useCallback(
    (op: string, args: EditArgs = {}) => {
      if (busy || running || !ready) return;
      setBusy(true);
      send({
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
      });
    },
    [busy, running, ready, send, visit, unitId],
  );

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
      else if (slot && unit?.slots.some((s) => s.id === slot)) setSlotId(slot);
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
    setBusy(false);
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
  }, [unit, state, stage, layer, tab, activeSlotId, geneIndex]);

  // 行 287-313 —— 全部按窗口尺寸算
  const wide = size.w >= 1100;
  const compact = size.w < 750;
  const market = tab === "market";
  // 行 289-290 —— 断点量的是腔体高；容器已让出 BridgeWindow.xaml:231 的 54px，直接用 size.h
  const mastHeight = size.h < 500 ? 46 : size.h < 660 ? 60 : 74;
  const titleSize = size.w < 750 ? 19 : 24; // 行 291
  const sealSize = mastHeight < 54 ? 32 : 44; // 行 292
  const showRoster = wide && !market; // 行 295-296
  const showSpecimen = !market && (!compact || focusModel); // 行 303
  const showEditor = !market && (!compact || !focusModel); // 行 304
  const viewFr = size.w >= 950 ? 1.15 : 0.88; // 行 311

  const clipName = clips[clipIndex] ?? "";
  const clipLabel = clips.length === 0 ? "无可切换动作" : "动作 · " + (CLIP_LABEL[clipName] ?? clipName);
  const layerLabel = layer === "internal" ? "体内组织" : layer === "external" ? "体外组织" : "全部组织";
  const dot = busy ? "#65d9ff" : !ready ? QUIET : dirty ? ACCENT : JADE; // 行 128-131 / 324

  return (
    <div
      ref={root}
      data-screen="primal"
      style={{
        position: "absolute",
        inset: 0,
        top: "var(--ss-panel-offset)", // BridgeWindow.xaml:231 FacilityPanel Margin="0,54,0,0"
        display: "grid",
        gridTemplateRows: "auto auto minmax(0, 1fr) auto",
        padding: "8px 12px", // 行 99 —— Grid Margin 12,8,12,8
        boxSizing: "border-box",
        background: "#0d1512", // 行 1 —— Background
        color: "#efe8d6", // 行 1 —— Foreground
        fontFamily: "var(--ss-font)",
        fontSize: "var(--ss-font-size)",
      }}
    >
      <Mast
        height={mastHeight}
        titleSize={titleSize}
        sealSize={sealSize}
        used={ready && state ? state.used : null}
        capacity={ready && state ? state.capacity : null}
        credits={credits}
      />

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

      {/* 行 149-202 —— Work：196px / 1.15* / 1.05* 三列 */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: (showRoster ? "196px" : "0px") + " " + viewFr + "fr 1.05fr",
          gridTemplateRows: "minmax(0, 1fr)",
          position: "relative",
          minHeight: 0,
        }}
      >
        {showRoster ? (
          <div style={{ gridColumn: "1", gridRow: "1", minHeight: 0 }}>
            <Roster
              units={state?.units ?? []}
              unitId={unitId}
              onlyUnlocked={onlyUnlocked}
              onToggleFilter={() => setOnlyUnlocked((v) => !v)}
              onSelect={selectUnit}
            />
          </div>
        ) : null}

        {/* 行 165-190 —— 中央标本腔 */}
        <div
          style={{
            gridColumn: compact ? "2 / span 2" : "2",
            gridRow: "1",
            display: showSpecimen ? "grid" : "none",
            gridTemplateRows: "auto minmax(0, 1fr) auto",
            position: "relative",
            background: "#0d1916", // 行 165
            margin: "0 8px 0 0",
            minHeight: 0,
          }}
        >
          <CommandSkin state="primal-panel" />
          <div style={{ position: "relative", display: "flex", alignItems: "center", margin: "10px 14px 4px" }}>
            <span style={{ fontSize: "18.5px", fontWeight: 700, color: "#fff2ce" }}>{unit?.name ?? "—"}</span>
            {/* 行 174 —— 形态标签 12 · Margin 10,4,0,0 · #98C0A8 */}
            <span style={{ fontSize: "12px", color: "#98c0a8", margin: "4px 0 0 10px" }}>
              {unit?.id === "AP_DH_DehakaCoop" && tab === "organ" ? (stage === "young" ? "幼体" : "巨兽") : ""}
            </span>
            {/* 行 169-171 —— 状态徽章 */}
            <span
              style={{
                marginLeft: "auto",
                borderRadius: "3px",
                border: "1px solid " + (unit?.unlocked ? "#4b795d" : "#8c723e"),
                background: "#162820",
                padding: "2px 8px",
                fontSize: "11.5px",
                color: unit?.unlocked ? JADE : ACCENT,
              }}
            >
              {unit?.unlocked ? "已解锁 · 可改造" : "未解锁 · 仅预览"}
            </span>
          </div>

          {/* 行 177-181 —— 视口 + 爪形框 */}
          <div style={{ position: "relative", overflow: "hidden", margin: "2px 8px 4px", minHeight: 0 }}>
            <Preview
              config={previewConfig}
              visible={showSpecimen}
              command={cmd}
              hover={hover}
              onModel={onModel}
              onPick={onPick}
              onHover={onPreviewHover}
              onError={onError}
            />
            <CommandSkin state="primal-claw-frame" />
          </div>

          {/* 行 184-188 —— 视角常显；行 517 —— 旋转/动作/形态/组织只在器官页 */}
          <div style={{ position: "relative", display: "flex", flexWrap: "wrap", margin: "2px 10px 8px" }}>
            <ChamberButton onClick={() => pushCmd("reset")}>复位视角</ChamberButton>
            {tab === "organ" ? (
              <>
                <ChamberButton
                  style={{ color: autoSpin ? ACCENT : undefined }}
                  onClick={() => {
                    const next = !autoSpin;
                    setAutoSpin(next);
                    pushCmd("spin", next ? "on" : "off");
                  }}
                >
                  {autoSpin ? "旋转 · 开" : "旋转 · 关"}
                </ChamberButton>
                <ChamberButton disabled={clips.length <= 1} onClick={() => {
                  if (!clips.length) return;
                  const next = (clipIndex + 1) % clips.length;
                  setClipIndex(next);
                  pushCmd("clip", clips[next]);
                }}>
                  {clipLabel}
                </ChamberButton>
                {unit?.id === "AP_DH_DehakaCoop" ? (
                  <ChamberButton onClick={() => setStage((v) => (v === "young" ? "mammoth" : "young"))}>
                    {"形态 · " + (stage === "young" ? "幼体" : "巨兽")}
                  </ChamberButton>
                ) : null}
                <ChamberButton onClick={() => setLayer((v) => (v === "all" ? "internal" : v === "internal" ? "external" : "all"))}>
                  {layerLabel}
                </ChamberButton>
              </>
            ) : null}
          </div>
        </div>

        {/* 行 193-196 —— 右栏检视器 */}
        <div
          style={{
            gridColumn: compact ? "2 / span 2" : "3",
            gridRow: "1",
            display: showEditor ? "grid" : "none",
            gridTemplateRows: "minmax(0, 1fr)",
            position: "relative",
            minHeight: 0,
          }}
        >
          <CommandSkin state="primal-panel" />
          <div
            ref={inspector}
            className={scroll.root}
            style={{ position: "relative", margin: "8px", minHeight: 0, pointerEvents: busy ? "none" : undefined }}
          >
            {/* 行 195 —— Inspector Margin 6,4,6,8 */}
            <div style={{ margin: "4px 6px 8px" }}>
              {state && unit ? (
                <Genome
                  state={state}
                  unit={unit}
                  tab={tab === "gene" ? "gene" : "organ"}
                  slotId={activeSlotId}
                  gene={geneIndex}
                  expression={expr}
                  hoverKey={hoverKey}
                  onlySpare={onlySpare}
                  editable={editable}
                  onSelectSlot={(id) => setSlotId(id)}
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
                <Line size={12.5} color={QUIET}>
                  {ready ? "没有可改造的原始单位。" : "正在读取原始部队…"}
                </Line>
              )}
            </div>
          </div>
        </div>

        {/* 行 199-202 —— 科技页盖住三列 */}
        {market ? (
          <div style={{ gridColumn: "1 / -1", gridRow: "1", position: "relative", minHeight: 0 }}>
            <CommandSkin state="primal-panel" />
            <div className={scroll.root} style={{ position: "relative", margin: "8px 10px", minHeight: 0, height: "100%" }}>
              <div style={{ margin: "4px 6px" }}>
                <Market
                  facility={facilityFrame && facilityFrame.commander === "dehaka" ? facilityFrame : null}
                  columns={size.w >= 1100 ? 3 : size.w >= 760 ? 2 : 1}
                  running={running}
                  onBuy={(token) => send({ action: "facility_buy", token })}
                />
              </div>
            </div>
          </div>
        ) : null}
      </div>

      {/* 行 206-216 —— 底栏 */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          margin: "7px 0 0",
          padding: "5px 8px",
          background: "#0f1b17",
          border: "1px solid #395a47",
          borderRadius: "4px",
        }}
      >
        {/* xaml:207-216 —— DockPanel：右边 WrapPanel 先占位，左边 StackPanel（圆点 + 文字）在剩余宽度里垂直居中 */}
        <div style={{ flex: 1, minWidth: 0, display: "flex", alignItems: "center" }}>
          <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: dot, margin: "0 8px 0 4px", flexShrink: 0 }} />
          <span style={{ minWidth: 0, fontSize: "12.5px", lineHeight: "normal", color: QUIET, marginRight: "8px", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
            {feedback}
          </span>
        </div>
        <div style={{ marginLeft: "auto", display: "flex", flexShrink: 0 }}>
          <ChamberButton disabled={!canCommit} onClick={() => change("discard")}>
            撤销更改
          </ChamberButton>
          <PrimalPrimary disabled={!canCommit} onClick={() => change("save")}>
            确认改造
          </PrimalPrimary>
        </div>
      </div>
    </div>
  );
}
