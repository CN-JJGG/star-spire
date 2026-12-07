import { makeStyles } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { useSession } from "../../session/client";
import type { Action } from "../../protocol/actions";
import { DefaultAction, overlay, SettingsTab, SettingsTabSelected } from "../../ui";
import {
  ACCENT,
  C,
  FacilityFrame,
  FactionButton,
  ItemIcon,
  SectionHeader,
  bool,
  has,
  hexColor,
  num,
  obj,
  rankColor,
  rows,
  str,
} from "./parts";
import type { Obj } from "./parts";

/**
 * 帝国政策 —— 逐行照 MengskStatecraft.cs:408-780（ShowMengskPolicy / PromptReplacePolicySlot）。
 * 帧字段见 Backend/slay_mengsk_statecraft.py:1547-1711（government / slots / ownedPolicies / topbarSkills / pendingCount）。
 */

/** 政策库分类页签（MengskStatecraft.cs:606）。 */
export const POLICY_FILTERS = ["全部", "顶部支援", "军事槽", "经济槽", "内政槽", "通配槽"] as const;
export type PolicyFilter = (typeof POLICY_FILTERS)[number];

/**
 * session.py:526-531 —— slot_policy(..., command.get("policy"))；policy 为 null 表示卸下
 * （Backend/slay_mengsk_statecraft.py:914-925 的 `if not policy_id` 分支）。
 */
const unslot = (send: (action: Action) => void, slot: number) => send({ action: "mengsk_slot", slot, policy: null });

const useStyles = makeStyles({
  /** 政策卡槽（MengskStatecraft.cs:514-596）：226×172 */
  slotCard: { width: "226px", height: "172px", display: "flex", flexDirection: "column", flexShrink: 0 },
  /** 表头两条色带（MengskStatecraft.cs:515-518）：整行底色 + 1.5px 下边线，色由槽位的 slotColor 给 */
  slotHeadBg: { background: "rgba(16,30,44,0.235)" },
  slotHead: { borderBottom: "1.5px solid", padding: "4px 8px", marginBottom: "6px", fontSize: "12.5px", fontWeight: 700 },
  slotBoard: { display: "flex", flexWrap: "wrap", marginBottom: "8px" },
  cardTop: { display: "flex", alignItems: "flex-start" },
  cardTitle: { fontSize: "13.5px", fontWeight: 700, color: "#FFFFFF" },
  cardMeta: { fontSize: "11.2px" },
  descHidden: { flex: 1, minHeight: 0, overflow: "hidden" },
  descSlot: { fontSize: "12px", color: C.gainsboro, lineHeight: "17.2px", whiteSpace: "pre-wrap" },
  descLib: { fontSize: "12.4px", color: C.aliceBlue },
  emptyText: { flex: 1, display: "flex", alignItems: "center", justifyContent: "center", textAlign: "center", fontSize: "12.2px", color: C.lightSlateGray, lineHeight: "19px", whiteSpace: "pre-wrap" },
  /** 政体横幅（MengskStatecraft.cs:430-476） */
  govPanel: { display: "flex", alignItems: "center" },
  govInfo: { display: "flex", flexDirection: "column", justifyContent: "center", minWidth: 0 },
  govTitleRow: { display: "flex", alignItems: "center", flexWrap: "wrap", marginBottom: "4px" },
  govName: { fontSize: "20px", fontWeight: 700, color: "#FFE29E", marginRight: "10px" },
  govBadge: { borderRadius: "3px", padding: "2px 8px", background: "rgba(42,76,102,0.216)", border: "1px solid", fontSize: "11.8px", color: C.lightCyan },
  govDesc: { fontSize: "13.5px", color: C.aliceBlue, lineHeight: "20px", whiteSpace: "pre-wrap" },
  /** 顶部面板技能（MengskStatecraft.cs:479-496）：chip 最大 360，卡宽 376 */
  chipRow: { display: "flex", flexWrap: "wrap" },
  chip: { display: "flex", maxWidth: "360px" },
  chipText: { margin: "0 4px 0 8px", display: "flex", flexDirection: "column", justifyContent: "center", flex: 1, minWidth: 0 },
  chipName: { fontSize: "13.5px", fontWeight: 700, color: C.wheat },
  chipDesc: { fontSize: "11.8px", color: C.lightSteelBlue, whiteSpace: "pre-wrap" },
  /** 政策库（MengskStatecraft.cs:639-751）：238×196 */
  libWrap: { display: "flex", flexWrap: "wrap" },
  libCard: { width: "238px", height: "196px", display: "flex", flexDirection: "column", flexShrink: 0 },
  /** MengskStatecraft.cs:724-730 —— TextWrapping=Wrap；显式行高留 1px，两行文字才塞得进 196 高的卡 */
  libTitle: { fontSize: "14px", fontWeight: 700, lineHeight: "18.5px" },
  libMeta: { display: "flex", flexWrap: "wrap", marginTop: "2px", fontSize: "11.5px" },
  filterBar: { display: "flex", flexWrap: "wrap", margin: "0 2px 8px" },
  emptyLibrary: { fontSize: "13.5px", color: C.lightSteelBlue, margin: "6px", whiteSpace: "pre-wrap" },
  promptText: { fontSize: "14.5px", color: C.lightSteelBlue, margin: "2px 3px", whiteSpace: "pre-wrap" },
});

/** MengskStatecraft.cs:757-779 —— 槽位已满时的替换浮窗（OverlayPanel 480×420）。 */
function promptReplace(policyId: string, policyName: string, compatSlots: number[], slots: Obj[]) {
  overlay.push({
    title: `装入《${policyName}》`,
    width: 480,
    height: 420,
    render: (handle) => (
      <ReplacePanel
        policyId={policyId}
        compatSlots={compatSlots}
        slots={slots}
        close={handle.close}
      />
    ),
  });
}

function ReplacePanel({
  policyId,
  compatSlots,
  slots,
  close,
}: {
  policyId: string;
  compatSlots: number[];
  slots: Obj[];
  close: () => void;
}) {
  const s = useStyles();
  const { send } = useSession();
  return (
    <div style={{ margin: "18px" }}>
      <div className={s.promptText}>当前兼容槽位已满，请选择要替换的目标政策槽：</div>
      {compatSlots.map((idx) => {
        const slot = slots[idx] ?? {};
        const cur = has(slot["equipped"]) ? str(obj(slot["equipped"]), "zh") : "空置";
        return (
          <FactionButton
            key={idx}
            style={{ marginTop: "8px", minHeight: "36px", display: "flex" }}
            onClick={() => {
              close();
              send({ action: "mengsk_slot", slot: idx, policy: policyId });
            }}
          >
            {`替换 ${idx + 1}号${str(slot, "slotName")}（当前：${cur}）`}
          </FactionButton>
        );
      })}
      <div style={{ marginTop: "14px" }}>
        {/* MengskStatecraft.cs:775 —— ActionButton("取消")，走默认按钮模板 */}
        <DefaultAction onClick={close}>取消</DefaultAction>
      </div>
    </div>
  );
}

export function Policy({
  snap,
  filter,
  onFilter,
}: {
  snap: Obj;
  filter: PolicyFilter;
  onFilter: (next: PolicyFilter) => void;
}) {
  const s = useStyles();
  const { send } = useSession();
  const running = bool(snap, "running");
  const gov = obj(snap["government"]);
  const slots = rows(snap["slots"]);
  const owned = rows(snap["ownedPolicies"]);
  const topbar = rows(snap["topbarSkills"]);
  const pendingCount = num(snap, "pendingCount");
  const floorsDone = num(snap, "floorsDone");
  const nextDraftIn = num(snap, "nextDraftIn");
  const totalCatalogCount = num(snap, "totalCatalogCount");
  const equippedCount = slots.filter((slot) => has(slot["equipped"])).length;

  const children: ReactNode[] = [];

  /* 1. 当前执政政体 */
  children.push(
    <SectionHeader
      key="gov"
      title={`当前执政政体（第 ${num(gov, "act")} 阶层）`}
      accent={ACCENT}
      subtitle={`已完成 ${floorsDone} 层 · 距下次政策四选一还有 ${nextDraftIn} 层`}
    />,
  );
  children.push(
    <FacilityFrame key="gov-card" stripe={C.gold}>
      <div className={s.govPanel}>
        <ItemIcon icon={str(gov, "icon")} quality={Math.min(4, num(gov, "act"))} size={58} />
        <div className={s.govInfo} style={{ marginLeft: "14px", flex: 1 }}>
          <div className={s.govTitleRow}>
            <span className={s.govName}>{str(gov, "zh")}</span>
            <span className={s.govBadge} style={{ borderColor: ACCENT }}>
              {`开放 ${num(gov, "slotCount")} 个政策卡槽（第2/3/4阶层初始馈赠后可改组政体）`}
            </span>
          </div>
          <div className={s.govDesc}>{str(gov, "desc")}</div>
        </div>
        {pendingCount > 0 && !running ? (
          <FactionButton style={{ marginLeft: "12px" }} onClick={() => send({ action: "refresh" })}>
            {`处理待办政务 (${pendingCount})`}
          </FactionButton>
        ) : null}
      </div>
    </FacilityFrame>,
  );

  /* 2. 顶部面板技能（独立施法台共享天命皇权） */
  if (topbar.length > 0) {
    children.push(
      <SectionHeader
        key="topbar"
        title={`顶部面板技能（${topbar.length} / 4）`}
        accent={C.orange}
        subtitle="独立施法台共享天命皇权"
      />,
    );
    children.push(
      <div className={s.chipRow} key="topbar-row">
        {topbar.map((sk, i) => (
          <FacilityFrame key={i} stripe={C.orange} style={{ width: "376px" }}>
            {/* MengskStatecraft.cs:485-492 —— chip 本身是 DockPanel MaxWidth 360，图标靠左、文字撑满剩余宽度 */}
            <div className={s.chip}>
              <ItemIcon icon={str(sk, "icon")} quality={num(sk, "quality")} size={38} />
              <div className={s.chipText}>
                <span className={s.chipName}>{str(sk, "zh")}</span>
                <span className={s.chipDesc}>{str(sk, "desc")}</span>
              </div>
            </div>
          </FacilityFrame>
        ))}
      </div>,
    );
  }

  /* 3. 执政政策槽位 */
  children.push(
    <SectionHeader
      key="slots"
      title={`执政政策槽位（已装配 ${equippedCount} / ${slots.length}）`}
      accent={ACCENT}
      subtitle="军事槽可装入军事或顶部支援卡 · 通配槽可装入任意法案"
    />,
  );
  children.push(
    <div className={s.slotBoard} key="slot-board">
      {slots.map((slot) => {
        const idx = num(slot, "index");
        const slotType = str(slot, "slotType");
        const slotName = str(slot, "slotName");
        const slotBrush = hexColor(str(slot, "slotColor"), "#4682B4");
        const equipped = obj(slot["equipped"]);
        const hasCard = has(slot["equipped"]);
        const filterTarget: PolicyFilter =
          slotType === "military" ? "军事槽" : slotType === "economic" ? "经济槽" : slotType === "statecraft" ? "内政槽" : "全部";
        return (
          <FacilityFrame key={idx} stripe={slotBrush}>
            <div className={s.slotCard}>
              {/* 515-518 —— Border{BorderThickness 0,0,0,1.5}：只有下边线，左右不描边；文字与下边线同色 */}
              <div className={s.slotHeadBg}>
                <div className={s.slotHead} style={{ borderColor: slotBrush, color: slotBrush }}>
                  {`${idx + 1}号 · ${slotName}`}
                </div>
              </div>
              {hasCard ? (
                <>
                  <div className={s.cardTop}>
                    <ItemIcon icon={str(equipped, "icon")} quality={num(equipped, "quality")} size={38} />
                    <div style={{ marginLeft: "6px", display: "flex", flexDirection: "column", justifyContent: "center", minWidth: 0 }}>
                      <span className={s.cardTitle} style={{ whiteSpace: "pre-wrap" }}>
                        {str(equipped, "zh")}
                      </span>
                      <span className={s.cardMeta} style={{ color: rankColor(num(equipped, "quality")) }}>
                        {`${str(equipped, "rarity")} · ${str(equipped, "slotLabel")}`}
                      </span>
                    </div>
                  </div>
                  <div className={s.descHidden}>
                    <div className={s.descSlot}>{str(equipped, "desc")}</div>
                  </div>
                  <FactionButton disabled={running} style={{ marginTop: "6px", minHeight: "26px" }} onClick={() => unslot(send, idx)}>
                    卸下法案
                  </FactionButton>
                </>
              ) : (
                <>
                  <div className={s.emptyText}>
                    {slotType === "wildcard"
                      ? "空置通配槽位\n可装入任意类型政策卡或顶部支援卡"
                      : slotType === "military"
                        ? "空置军事槽位\n可装入军事卡或顶部面板支援卡"
                        : `空置${slotName}\n从下方政策库点击装入`}
                  </div>
                  <FactionButton style={{ marginTop: "6px", minHeight: "26px" }} onClick={() => onFilter(filterTarget)}>
                    筛选匹配法案
                  </FactionButton>
                </>
              )}
            </div>
          </FacilityFrame>
        );
      })}
    </div>,
  );

  /* 4. 政策卡库 + 分类筛选 */
  children.push(
    <SectionHeader
      key="library"
      title={`政策卡（ ${owned.length} / ${totalCatalogCount} 张）`}
      accent={ACCENT}
      subtitle="每 3 层可选一张政策卡"
    />,
  );
  children.push(
    <div className={s.filterBar} key="filters">
      {POLICY_FILTERS.map((name) => {
        /* MengskStatecraft.cs:613 —— 选中走 SettingsTabSelected（xaml:43，前景 #F1FAFF），未选走 SettingsTab */
        const Tab = filter === name ? SettingsTabSelected : SettingsTab;
        return (
          <Tab
            key={name}
            /* xaml:42 只有 MinHeight 30；alignSelf stretch 会被 flex 行拉到最高一枚，这里给回 30 */
            style={{ minHeight: "30px", height: "30px", margin: "0 6px 4px 0" }}
            onClick={() => onFilter(name)}
          >
            {name}
          </Tab>
        );
      })}
    </div>,
  );

  const filtered = owned.filter((card) => {
    if (filter === "全部") return true;
    if (filter === "军事槽") return ["军事槽", "顶部支援"].includes(str(card, "slotName"));
    return str(card, "slotName") === filter;
  });

  if (filtered.length === 0) {
    children.push(
      <FacilityFrame key="empty">
        <div className={s.emptyLibrary}>
          {owned.length === 0
            ? "当前尚未拥有政策法案。每完成 3 个航线楼层（或通过特定莫比斯政务事件）即可从 4 张随机品质法案中颁布 1 张。"
            : `当前筛选分类【${filter}】下暂无已拥有的政策卡。`}
        </div>
      </FacilityFrame>,
    );
    return <>{children}</>;
  }

  children.push(
    <div className={s.libWrap} key="cards">
      {filtered.map((card) => {
        const pid = str(card, "id");
        const quality = num(card, "quality");
        const isEquipped = card["equipped"] === true;
        const compatibleSlots = (Array.isArray(card["compatibleSlots"]) ? card["compatibleSlots"] : []).map((v) =>
          typeof v === "number" ? v : -1,
        );
        let label = "";
        let enabled = false;
        let run: () => void = () => {};
        if (isEquipped) {
          /* MengskStatecraft.cs:657-670 —— 发槽位的 index 字段，不是数组下标 */
          const eqSlot = slots.find((slot) => has(slot["equipped"]) && str(obj(slot["equipped"]), "id") === pid);
          const eqIndex = eqSlot ? num(eqSlot, "index") : -1;
          label = "已装配 · 点击卸下";
          enabled = !running && eqIndex >= 0;
          run = () => unslot(send, eqIndex);
        } else {
          // MengskStatecraft.cs:674-696 —— 先找空着的专用槽，再退到空着的通配槽
          let target = compatibleSlots.find((ci) => {
            const slot = slots[ci];
            return slot && !has(slot["equipped"]) && str(slot, "slotType") !== "wildcard";
          });
          if (target === undefined) {
            target = compatibleSlots.find((ci) => slots[ci] && !has(slots[ci]["equipped"]));
          }
          if (target !== undefined) {
            const slotName = str(slots[target], "slotName");
            label = `装入 ${target + 1}号${slotName}`;
            enabled = !running;
            run = () => send({ action: "mengsk_slot", slot: target, policy: pid });
          } else if (compatibleSlots.length > 0) {
            label = "替换已有槽位…";
            enabled = !running;
            run = () => promptReplace(pid, str(card, "zh"), compatibleSlots, slots);
          } else {
            label = "当前政体无匹配槽";
          }
        }
        return (
          <FacilityFrame key={pid} stripe={isEquipped ? C.gold : rankColor(quality)}>
            <div className={s.libCard}>
              <div className={s.cardTop}>
                <ItemIcon icon={str(card, "icon")} quality={quality} size={42} />
                <div style={{ marginLeft: "8px", display: "flex", flexDirection: "column", justifyContent: "center", minWidth: 0 }}>
                  <span className={s.libTitle} style={{ color: isEquipped ? "#FFE498" : "#FFFFFF" }}>
                    {str(card, "zh")}
                  </span>
                  <span className={s.libMeta}>
                    <span style={{ color: rankColor(quality) }}>{`${str(card, "rarity")} · `}</span>
                    <span style={{ color: hexColor(str(card, "slotColor"), "#4682B4"), fontWeight: 600 }}>
                      {str(card, "slotName")}
                    </span>
                  </span>
                </div>
              </div>
              <div className={s.descHidden}>
                <div className={s.descLib}>{str(card, "desc")}</div>
              </div>
              <FactionButton disabled={!enabled} style={{ marginTop: "6px", minHeight: "28px" }} onClick={run}>
                {label}
              </FactionButton>
            </div>
          </FacilityFrame>
        );
      })}
    </div>,
  );

  return <>{children}</>;
}
