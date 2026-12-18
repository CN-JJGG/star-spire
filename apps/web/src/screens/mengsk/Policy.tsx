import { highlightDescription } from "../../ui/textHighlights";
import type { CSSProperties } from "react";
import { useSession } from "../../session/client";
import type { Action } from "../../protocol/actions";
import { overlay } from "../../ui";
import {
  Button,
  Card,
  Chip,
  CommanderArt,
  EmptyState,
  Grid,
  Hero,
  ItemIcon,
  Plate,
  Reveal,
  SectionHeader,
  Stack,
  Tabs,
  rankColor,
} from "../../ui/commander";
import { KorhalArt, bool, has, hexColor, num, obj, rows, str } from "./parts";
import type { Obj } from "./parts";

/**
 * 帝国政策 · 帝国法典 —— 行为照 MengskStatecraft.cs:408-780（ShowMengskPolicy / PromptReplacePolicySlot）。
 *
 * 政体是扉页（立绘 + 政体名 + 阶层 + 待办政务），政策槽是编号卷宗（带「已装配 / 空置」印记），
 * 政策库是法条（卷宗标签筛选）。帧字段见 Backend/slay_mengsk_statecraft.py:1547-1711。
 */

/** 政策库分类页签（MengskStatecraft.cs:606）。 */
export const POLICY_FILTERS = ["全部", "顶部支援", "军事槽", "经济槽", "内政槽", "通配槽"] as const;
export type PolicyFilter = (typeof POLICY_FILTERS)[number];

/**
 * session.py:526-531 —— slot_policy(..., command.get("policy"))；policy 为 null 表示卸下
 * （Backend/slay_mengsk_statecraft.py:914-925 的 `if not policy_id` 分支）。
 */
const unslot = (send: (action: Action) => void, slot: number) => send({ action: "mengsk_slot", slot, policy: null });

/** MengskStatecraft.cs:757-779 —— 槽位已满时的替换浮窗（OverlayPanel 480×420）。 */
function promptReplace(policyId: string, policyName: string, compatSlots: number[], slots: Obj[]) {
  overlay.push({
    title: "装入《" + policyName + "》",
    width: 480,
    height: 420,
    picker: true,
    render: (handle) => (
      <ReplacePanel policyId={policyId} compatSlots={compatSlots} slots={slots} close={handle.close} />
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
  const { send } = useSession();
  return (
    <Stack>
      <p className="mk-note">当前兼容槽位已满，请选择要替换的目标政策槽：</p>
      {compatSlots.map((idx) => {
        const slot = slots[idx] ?? {};
        const cur = has(slot["equipped"]) ? str(obj(slot["equipped"]), "zh") : "空置";
        return (
          <Button
            key={idx}
            block
            sound="Push"
            onClick={() => {
              close();
              send({ action: "mengsk_slot", slot: idx, policy: policyId });
            }}
          >
            {"替换 " + (idx + 1) + "号" + str(slot, "slotName") + "（当前：" + cur + "）"}
          </Button>
        );
      })}
      {/* MengskStatecraft.cs:775 —— ActionButton("取消") */}
      <Button variant="ghost" sound="Push" onClick={close}>
        取消
      </Button>
    </Stack>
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

  const filtered = owned.filter((card) => {
    if (filter === "全部") return true;
    if (filter === "军事槽") return ["军事槽", "顶部支援"].includes(str(card, "slotName"));
    return str(card, "slotName") === filter;
  });

  return (
    <>
      {/* 1. 政体扉页 */}
      <Reveal index={0}>
        <Hero className="mk-codex" minHeight={190}>
          <div className="mk-codex-planet">
            <KorhalArt />
          </div>
          <div className="mk-codex-main">
            <span className="mk-codex-kicker">{"当前执政政体 · 第 " + num(gov, "act") + " 阶层"}</span>
            <div className="mk-codex-head">
              <ItemIcon icon={str(gov, "icon")} quality={Math.min(4, num(gov, "act"))} size={64} />
              <div className="mk-codex-title">{str(gov, "zh")}</div>
            </div>
            <p className="mk-codex-desc">{highlightDescription(str(gov, "desc"))}</p>
            <div className="mk-codex-meta">
              <Chip tone="accent">{"开放 " + num(gov, "slotCount") + " 个政策卡槽"}</Chip>
              <Chip>{"已完成 " + floorsDone + " 层"}</Chip>
              <Chip>{"距下次政策四选一还有 " + nextDraftIn + " 层"}</Chip>
              <span className="mk-codex-note">第2/3/4阶层初始馈赠后可改组政体</span>
              {pendingCount > 0 && !running ? (
                <Button variant="gold" sound="Push" onClick={() => send({ action: "refresh" })}>
                  {"处理待办政务 (" + pendingCount + ")"}
                </Button>
              ) : null}
            </div>
          </div>
          <CommanderArt id="mengsk" height="auto" className="mk-codex-art" bust />
        </Hero>
      </Reveal>

      {/* 2. 顶部面板技能（独立施法台共享天命皇权） */}
      {topbar.length > 0 ? (
        <Reveal index={1}>
          <Stack>
            <SectionHeader title={"顶部面板技能（" + topbar.length + " / 4）"} sub="独立施法台共享天命皇权" />
            <Grid min={300}>
              {topbar.map((sk, i) => (
                <Plate key={i}>
                  <div className="mk-skill">
                    <ItemIcon icon={str(sk, "icon")} quality={num(sk, "quality")} size={40} />
                    <div className="mk-skill-text">
                      <span className="ck-card-title" style={{ color: "var(--ck-gold)" }}>
                        {str(sk, "zh")}
                      </span>
                      <span className="ck-card-text" style={{ marginTop: 2 }}>
                        {highlightDescription(str(sk, "desc"))}
                      </span>
                    </div>
                  </div>
                </Plate>
              ))}
            </Grid>
          </Stack>
        </Reveal>
      ) : null}

      {/* 3. 执政政策槽位 —— 编号卷宗 */}
      <Reveal index={2}>
        <Stack>
          <SectionHeader
            title={"执政政策槽位（已装配 " + equippedCount + " / " + slots.length + "）"}
            sub="军事槽可装入军事或顶部支援卡 · 通配槽可装入任意法案"
          />
          <Grid min={250} style={{ gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))" }}>
            {slots.map((slot) => {
              const idx = num(slot, "index");
              const slotType = str(slot, "slotType");
              const slotName = str(slot, "slotName");
              const slotBrush = hexColor(str(slot, "slotColor"), "var(--ck-accent)");
              const equipped = obj(slot["equipped"]);
              const hasCard = has(slot["equipped"]);
              const filterTarget: PolicyFilter =
                slotType === "military" ? "军事槽" : slotType === "economic" ? "经济槽" : slotType === "statecraft" ? "内政槽" : "全部";
              const headStyle = { "--mk-slot": slotBrush } as CSSProperties;
              return (
                <Card key={idx} className="mk-dossier" stripe={slotBrush} tone="raised">
                  {/* 515-518 —— 槽位表头：下边线与文字同色 */}
                  <div className="mk-dossier-head" style={headStyle}>
                    <span className="mk-dossier-no">{"第 " + (idx + 1) + " 号"}</span>
                    <span className="mk-dossier-name">{slotName}</span>
                    <Chip className="mk-stamp" tone={hasCard ? "ok" : undefined}>
                      {hasCard ? "已装配" : "空置"}
                    </Chip>
                  </div>
                  {hasCard ? (
                    <>
                      <div className="ck-card-head">
                        <ItemIcon icon={str(equipped, "icon")} quality={num(equipped, "quality")} size={40} />
                        <div style={{ minWidth: 0 }}>
                          <div className="ck-card-title">{str(equipped, "zh")}</div>
                          <div className="ck-rank" style={{ color: rankColor(num(equipped, "quality")) }}>
                            {str(equipped, "rarity") + " · " + str(equipped, "slotLabel")}
                          </div>
                        </div>
                      </div>
                      <span className="ck-card-text" style={{ flex: 1 }}>
                        {highlightDescription(str(equipped, "desc"))}
                      </span>
                      <div className="ck-card-foot">
                        <Button block size="sm" sound="Push" disabled={running} onClick={() => unslot(send, idx)}>
                          卸下法案
                        </Button>
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="mk-dossier-empty">
                        <EmptyState
                          title={slotType === "wildcard" ? "空置通配槽位" : slotType === "military" ? "空置军事槽位" : "空置" + slotName}
                          text={
                            slotType === "wildcard"
                              ? "可装入任意类型政策卡或顶部支援卡"
                              : slotType === "military"
                                ? "可装入军事卡或顶部面板支援卡"
                                : "从下方政策库点击装入"
                          }
                        />
                      </div>
                      <div className="ck-card-foot">
                        <Button block size="sm" sound="Push" onClick={() => onFilter(filterTarget)}>
                          筛选匹配法案
                        </Button>
                      </div>
                    </>
                  )}
                </Card>
              );
            })}
          </Grid>
        </Stack>
      </Reveal>

      {/* 4. 政策卡库 + 分类筛选 —— 卷宗标签 + 法条 */}
      <Reveal index={3}>
        <Stack>
          <SectionHeader
            title={"政策卡（ " + owned.length + " / " + totalCatalogCount + " 张）"}
            sub="每 3 层可选一张政策卡"
            right={
              <Tabs
                items={POLICY_FILTERS.map((name) => ({ key: name, label: name }))}
                value={filter}
                sound={null}
                ariaLabel="政策库分类"
                onChange={(key) => onFilter(key as PolicyFilter)}
              />
            }
          />
          {filtered.length === 0 ? (
            <EmptyState
              text={
                owned.length === 0
                  ? "当前尚未拥有政策法案。每完成 3 个航线楼层（或通过特定莫比斯政务事件）即可从 4 张随机品质法案中颁布 1 张。"
                  : "当前筛选分类【" + filter + "】下暂无已拥有的政策卡。"
              }
            />
          ) : (
            <Grid min={250}>
              {filtered.map((card) => {
                const pid = str(card, "id");
                const quality = num(card, "quality");
                const isEquipped = card["equipped"] === true;
                const no = owned.findIndex((c) => str(c, "id") === pid) + 1;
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
                    label = "装入 " + (target + 1) + "号" + slotName;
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
                  <Card
                    key={pid}
                    stripe={isEquipped ? "var(--ck-gold)" : rankColor(quality)}
                    interactive
                    selected={isEquipped}
                  >
                    <div className="ck-card-head">
                      <ItemIcon icon={str(card, "icon")} quality={quality} size={42} />
                      <div style={{ minWidth: 0 }}>
                        <div className="ck-card-title" style={{ color: isEquipped ? "var(--ck-gold)" : undefined }}>
                          {str(card, "zh")}
                        </div>
                        <div className="ck-rank" style={{ color: rankColor(quality) }}>
                          {str(card, "rarity") + " · "}
                          <span style={{ color: hexColor(str(card, "slotColor"), "var(--ck-accent)"), fontWeight: 600 }}>
                            {str(card, "slotName")}
                          </span>
                        </div>
                      </div>
                      <span className="mk-law-no" style={{ marginLeft: "auto" }}>
                        {"第 " + no + " 条"}
                      </span>
                    </div>
                    <span className="ck-card-text" style={{ flex: 1 }}>
                      {highlightDescription(str(card, "desc"))}
                    </span>
                    <div className="ck-card-foot">
                      <Button
                        block
                        sound="Push"
                        variant={!enabled ? "default" : isEquipped ? "gold" : "primary"}
                        disabled={!enabled}
                        onClick={run}
                      >
                        {label}
                      </Button>
                    </div>
                  </Card>
                );
              })}
            </Grid>
          )}
        </Stack>
      </Reveal>
    </>
  );
}
