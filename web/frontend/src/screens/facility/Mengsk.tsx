import { useEffect, useState, type ReactNode } from "react";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import type {
  MengskBand, MengskBreakdown, MengskPolicyCard, MengskSlider, MengskSlot, ShellFrame,
} from "../../protocol/events";
import { Button } from "../../ui/Button";
import { Empty } from "../../ui/blocks";
import { t } from "../../i18n";
import { useTip } from "../route/Tip";
import { QuoteList, SectionCard, Todo, fill, fillNodes, quoteRows } from "./parts";

/**
 * 蒙斯克：帝国财政 + 执政政策 + 皇家卫队权限。
 * 数据源：slay_mengsk_statecraft.ui_snapshot（actions/facility.py 的 mengsk 分支 emit
 * mengsk_fiscal / mengsk_policy，载荷 = ui_snapshot + running）。store 把两个事件都放进
 * useSession().mengsk，因此这里只认这一帧；帧没到就显示等待，不编数值。
 *
 * 交互：预算刻度（mengsk_slider，后端 set_slider 有透支底线校验）与政策卡装配（mengsk_slot）。
 * Kivy 的装配是拖拽，这里改成两次点击：点已持有卡进「待装配」，再点槽位 → {slot, policy}；
 * 没选卡时点已装配槽位 → policy:"" 卸下（slot_policy 的 if not policy_id 分支清空该槽）。
 * 战斗锁来自设施帧的 running —— 与 actions/facility.py 的 env.running() 判定一致。
 * 顶部支援技能（topbarSkills）的 tooltip 走 ../route/Tip 的 markup 卡片；字段全来自
 * ui_snapshot（slay_mengsk_statecraft.py:1638-1649：zh/desc/rarity/color/slotLabel），
 * Kivy 侧没有对应 tooltip（它只把这几项当数据），属于 ➕ React 补的一层。
 */

type Props = { frame: ShellFrame; locked: boolean };

const num = (value: unknown, fallback = 0) => (typeof value === "number" ? value : fallback);
const str = (value: unknown) => (typeof value === "string" ? value : "");
const obj = (value: unknown) => (value && typeof value === "object" ? (value as Record<string, unknown>) : null);
const rows = (value: unknown) => (Array.isArray(value) ? value : []);

export interface MengskView {
  credits: number;
  overdraftLimit: number;
  creditFloor: number;
  stability: number;
  band: MengskBand;
  sliders: MengskSlider[];
  breakdown: MengskBreakdown;
  modifiers: { label: string; battles: number }[];
  history: string[];
  government: { id: string; act: number; zh: string; icon: string; desc: string; slotCount: number };
  slots: MengskSlot[];
  topbarSkills: MengskPolicyCard[];
  ownedPolicies: MengskPolicyCard[];
  totalCatalogCount: number;
  floorsDone: number;
  nextDraftIn: number;
  pendingCount: number;
}

function bandOf(raw: unknown): MengskBand {
  const row = obj(raw);
  return {
    code: num(row?.code),
    name: str(row?.name),
    color: str(row?.color),
    summary: str(row?.summary),
    people_buffs: num(row?.people_buffs),
    drop_interval: num(row?.drop_interval),
    drop_count: num(row?.drop_count),
    penalty_mutators: num(row?.penalty_mutators),
    rebel_interval: num(row?.rebel_interval),
  };
}

function policyOf(raw: unknown): MengskPolicyCard | null {
  const row = obj(raw);
  if (!row || typeof row.id !== "string") return null;
  const card: MengskPolicyCard = {
    id: row.id,
    zh: str(row.zh),
    desc: str(row.desc),
    icon: str(row.icon),
    quality: num(row.quality),
    rarity: str(row.rarity),
    color: str(row.color),
  };
  if (typeof row.slot === "string") card.slot = row.slot;
  if (typeof row.slotName === "string") card.slotName = row.slotName;
  if (typeof row.slotColor === "string") card.slotColor = row.slotColor;
  if (typeof row.slotLabel === "string") card.slotLabel = row.slotLabel;
  if (typeof row.equipped === "boolean") card.equipped = row.equipped;
  if (Array.isArray(row.compatibleSlots)) card.compatibleSlots = row.compatibleSlots.filter((n) => typeof n === "number");
  return card;
}

/** 把 useSession().mengsk 的 unknown 帧收窄成 ui_snapshot 的形状；缺字段按 0/空串，不补假数据。 */
export function readMengsk(raw: Record<string, unknown> | null): MengskView | null {
  if (!raw) return null;
  const gov = obj(raw.government);
  return {
    credits: num(raw.credits),
    overdraftLimit: num(raw.overdraftLimit),
    creditFloor: num(raw.creditFloor),
    stability: num(raw.stability),
    band: bandOf(raw.band),
    sliders: rows(raw.sliders).flatMap((entry) => {
      const row = obj(entry);
      if (!row || typeof row.key !== "string") return [];
      return [{
        key: row.key,
        title: str(row.title),
        subtitle: str(row.subtitle),
        active: row.active === true,
        level: num(row.level, 5),
        tierName: str(row.tierName),
        delta: num(row.delta),
        effect: str(row.effect),
        mutinyWarning: row.mutinyWarning === true,
        ownedList: str(row.ownedList),
      }];
    }),
    breakdown: {
      rgDelta: num(obj(raw.breakdown)?.rgDelta),
      trDelta: num(obj(raw.breakdown)?.trDelta),
      secDelta: num(obj(raw.breakdown)?.secDelta),
      taxDelta: num(obj(raw.breakdown)?.taxDelta),
      govPolDelta: num(obj(raw.breakdown)?.govPolDelta),
      interest: num(obj(raw.breakdown)?.interest),
      deficitLabel: str(obj(raw.breakdown)?.deficitLabel),
      netCredits: num(obj(raw.breakdown)?.netCredits),
      netStability: num(obj(raw.breakdown)?.netStability),
    },
    modifiers: rows(raw.modifiers).flatMap((entry) => {
      const row = obj(entry);
      return row ? [{ label: str(row.label), battles: num(row.battles) }] : [];
    }),
    history: rows(raw.history).flatMap((entry) => (typeof entry === "string" ? [entry] : [])),
    government: {
      id: str(gov?.id),
      act: num(gov?.act),
      zh: str(gov?.zh),
      icon: str(gov?.icon),
      desc: str(gov?.desc),
      slotCount: num(gov?.slotCount),
    },
    slots: rows(raw.slots).flatMap((entry) => {
      const row = obj(entry);
      if (!row) return [];
      return [{
        index: num(row.index),
        slotType: str(row.slotType),
        slotName: str(row.slotName),
        slotColor: str(row.slotColor),
        equipped: policyOf(row.equipped),
      }];
    }),
    topbarSkills: rows(raw.topbarSkills).flatMap((entry) => {
      const card = policyOf(entry);
      return card ? [card] : [];
    }),
    ownedPolicies: rows(raw.ownedPolicies).flatMap((entry) => {
      const card = policyOf(entry);
      return card ? [card] : [];
    }),
    totalCatalogCount: num(raw.totalCatalogCount),
    floorsDone: num(raw.floorsDone),
    nextDraftIn: num(raw.nextDraftIn),
    pendingCount: num(raw.pendingCount),
  };
}

const signed = (value: number) => (value > 0 ? `+${value}` : String(value));
const swatch = (color: string) => (color ? `#${color}` : "var(--edge)");

export function MengskPanels({ frame, locked }: Props) {
  // 设施帧到了就取一次财政/政策快照：真实后端由 actions/facility.py 的 mengsk 分支回帧。
  useEffect(() => { send({ action: "mengsk_fiscal" }); }, []);
  const view = readMengsk(useSession().mengsk);
  return (
    <>
      <SectionCard
        title={t("facility.mengsk.fiscal")}
        note={view
          ? fill(t("facility.mengsk.fiscalNote"), view.breakdown.deficitLabel, signed(view.breakdown.netCredits))
          : t("facility.mengsk.awaitingSnapshot")}
      >
        {view ? <Fiscal view={view} locked={locked} /> : <Empty text={t("facility.mengsk.awaitingFiscal")} />}
      </SectionCard>
      <SectionCard
        title={t("facility.mengsk.policy")}
        note={view
          ? fill(t("facility.mengsk.policyNote"), view.government.zh, view.slots.length)
          : t("facility.mengsk.awaitingSnapshot")}
      >
        {view ? <Policy view={view} locked={locked} /> : <Empty text={t("facility.mengsk.awaitingPolicy")} />}
      </SectionCard>
      <SectionCard
        title={t("facility.mengsk.royalPermissions")}
        note={fill(t("facility.itemsNote"), quoteRows(frame.permissions).length)}
      >
        <QuoteList list={frame.permissions} locked={locked} empty={t("facility.mengsk.noRoyalPermissions")} />
      </SectionCard>
    </>
  );
}

function Fiscal({ view, locked }: { view: MengskView; locked: boolean }) {
  const { breakdown } = view;
  return (
    <div className="facility__fiscal">
      <div className="facility__stats">
        <span><i>{t("route.hud.credits")}</i><b>{view.credits}</b></span>
        <span><i>{t("facility.mengsk.overdraft")}</i><b>{view.overdraftLimit}</b></span>
        <span><i>{t("facility.creditFloor")}</i><b>{view.creditFloor}</b></span>
        <span className="facility__band" style={{ borderColor: swatch(view.band.color) }}>
          <i>{t("facility.mengsk.stability")}</i><b>{view.stability}</b><em>{view.band.name}</em>
        </span>
      </div>
      <p className="facility__caption">{view.band.summary}</p>
      <ul className="facility__rails">
        {view.sliders.map((row) => (
          <li key={row.key} className={row.active ? "facility__rail" : "facility__rail facility__rail--off"}>
            <div className="facility__rail-head">
              <span className="facility__rail-name">{row.title}</span>
              <span className="facility__rail-tier">{row.tierName}</span>
              <span className={row.delta < 0 ? "facility__delta facility__delta--neg" : "facility__delta"}>
                {signed(row.delta)}
              </span>
            </div>
            <div className="facility__rail-track" role="group" aria-label={row.title}>
              {Array.from({ length: 9 }, (_, index) => {
                const level = index + 1;
                return (
                  <button
                    key={level}
                    type="button"
                    className={level === row.level ? "on" : ""}
                    aria-label={fill(t("facility.mengsk.sliderTier"), row.title, level, row.tierName)}
                    aria-pressed={level === row.level}
                    disabled={locked || !row.active}
                    onClick={() => send({ action: "mengsk_slider", key: row.key, level })}
                  />
                );
              })}
            </div>
            <p className="facility__caption">{row.subtitle}</p>
            <p className="facility__rail-effect">{row.effect}</p>
            {row.mutinyWarning ? <p className="facility__rail-warn">{t("facility.mengsk.mutiny")}</p> : null}
            {row.ownedList ? <p className="facility__caption">{fillNodes(t("facility.mengsk.roster"), row.ownedList)}</p> : null}
          </li>
        ))}
      </ul>
      <dl className="facility__breakdown">
        <div><dt>{t("facility.mengsk.budget.royal")}</dt><dd>{signed(breakdown.rgDelta)}</dd></div>
        <div><dt>{t("facility.mengsk.budget.trooper")}</dt><dd>{signed(breakdown.trDelta)}</dd></div>
        <div><dt>{t("facility.mengsk.budget.security")}</dt><dd>{signed(breakdown.secDelta)}</dd></div>
        <div><dt>{t("facility.mengsk.budget.tax")}</dt><dd>{signed(breakdown.taxDelta)}</dd></div>
        <div><dt>{t("facility.mengsk.budget.govPolicy")}</dt><dd>{signed(breakdown.govPolDelta)}</dd></div>
        <div><dt>{t("facility.mengsk.budget.interest")}</dt><dd>{signed(breakdown.interest)}</dd></div>
        <div className="facility__breakdown-net"><dt>{t("facility.mengsk.budget.netCredits")}</dt><dd>{signed(breakdown.netCredits)}</dd></div>
        <div className="facility__breakdown-net"><dt>{t("facility.mengsk.budget.netStability")}</dt><dd>{signed(breakdown.netStability)}</dd></div>
      </dl>
      {view.modifiers.length ? (
        <ul className="facility__mods">
          {view.modifiers.map((mod, index) => (
            <li key={`${mod.label}-${index}`}>{mod.battles ? fillNodes(t("facility.mengsk.remainingBattles"), mod.label, mod.battles) : mod.label}</li>
          ))}
        </ul>
      ) : null}
      {view.history.length ? (
        <p className="facility__caption">{fillNodes(t("facility.mengsk.history"), view.history.slice(-3).join(t("facility.mengsk.historySep")))}</p>
      ) : null}
    </div>
  );
}

function Policy({ view, locked }: { view: MengskView; locked: boolean }) {
  const [pending, setPending] = useState<string | null>(null);
  const tip = useTip();
  /** 顶部支援技能卡片：名称加粗 + 品质/槽位 + 说明（字段见 readMengsk 的 policyOf）。 */
  const skillTip = (card: MengskPolicyCard): ReactNode => (
    <>
      <b>{card.zh}</b>
      {card.rarity || card.slotLabel ? `\n${[card.rarity, card.slotLabel].filter(Boolean).join(" · ")}` : ""}
      {card.desc ? `\n${card.desc}` : ""}
    </>
  );
  const picked = pending ? view.ownedPolicies.find((card) => card.id === pending) ?? null : null;

  // 截图/联调钩子（与 App 的 ?panel= 同类）：?pending=<政策卡 id> 直接摆出待装配态。
  useEffect(() => {
    const id = new URLSearchParams(location.search).get("pending");
    if (id) setPending(id);
  }, []);

  // 待装配时 Esc 只取消选择，不关整个设施面板：Sheet 的 Esc 监听在冒泡阶段，这里先吃掉。
  useEffect(() => {
    if (!pending) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopImmediatePropagation();
      setPending(null);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [pending]);

  /** slay_mengsk_statecraft.slot_accepts：通配槽全收，军事槽收军事/顶部卡，其余同类才收。 */
  const accepts = (slot: MengskSlot, card: MengskPolicyCard) => {
    if (card.compatibleSlots) return card.compatibleSlots.includes(slot.index);
    if (!card.slot) return true;
    if (slot.slotType === "wildcard") return true;
    if (slot.slotType === "military") return card.slot === "military" || card.slot === "topbar";
    return card.slot === slot.slotType;
  };

  /** 选中卡 → 装配/替换；没选中 → 点已装配槽位卸下（policy 传空串，走 slot_policy 的卸载分支）。 */
  const slotAction = (slot: MengskSlot) => {
    if (locked) return;
    if (picked) {
      if (accepts(slot, picked)) send({ action: "mengsk_slot", slot: slot.index, policy: picked.id });
    } else if (slot.equipped) {
      send({ action: "mengsk_slot", slot: slot.index, policy: "" });
    }
    setPending(null);
  };

  const note = locked
    ? t("facility.mengsk.policyLocked")
    : picked
      ? fill(t("facility.mengsk.policyPicked"), picked.zh)
      : t("facility.mengsk.policyHint");

  return (
    <div
      className="facility__policy"
      onClick={(event) => {
        // 点空白取消：面板里点到非按钮区域就撤销待装配（按钮自己处理）。
        const target = event.target as Element | null;
        if (picked && !target?.closest("button")) setPending(null);
      }}
    >
      <div className="facility__gov">
        <b>{view.government.zh}</b>
        <em>{fillNodes(t("facility.mengsk.actHeader"), view.government.act, view.government.slotCount)}</em>
        <p>{view.government.desc}</p>
      </div>
      <ul className="facility__policy-slots">
        {view.slots.map((slot) => {
          const ready = picked ? accepts(slot, picked) : Boolean(slot.equipped);
          const state = picked && !ready ? " facility__policy-slot--off" : ready ? " is-active" : "";
          return (
            <li key={slot.index}>
              {/* 槽位是按钮：套 sc2-btn 的 9-slice 贴图 + 1px 边 + 底部发光条（slay_theme.button :325-362）。 */}
              <Button
                className={`facility__policy-slot${state}`}
                style={{ ["--slot" as string]: swatch(slot.slotColor) }}
                disabled={locked || !ready}
                onClick={() => slotAction(slot)}
                title={picked
                  ? fill(t("facility.mengsk.equipTo"), slot.slotName)
                  : slot.equipped
                    ? fill(t("facility.mengsk.unequip"), slot.equipped.zh)
                    : fill(t("facility.mengsk.slotEmpty"), slot.slotName)}
              >
                <span className="facility__policy-slotname">{slot.slotName}</span>
                {slot.equipped ? (
                  <span className="facility__policy-card" title={slot.equipped.desc}>
                    <b>{slot.equipped.zh}</b>
                    <em>{slot.equipped.rarity} · {slot.equipped.slotLabel ?? slot.slotName}</em>
                    <small>{slot.equipped.desc}</small>
                  </span>
                ) : <span className="facility__policy-empty">{t("facility.emptySlot")}</span>}
              </Button>
            </li>
          );
        })}
      </ul>
      <p className={picked ? "facility__policy-note facility__policy-note--on" : "facility__policy-note"}>{note}</p>
      {view.topbarSkills.length ? (
        <>
          <p className="facility__caption">{fillNodes(t("facility.mengsk.topbarSkills"), view.topbarSkills.length)}</p>
          <ul className="facility__mods">
            {view.topbarSkills.map((card) => (
              <li key={card.id} {...tip.bind(skillTip(card))}>
                <b>{card.zh}</b>：{card.desc}
              </li>
            ))}
          </ul>
        </>
      ) : <Todo>{t("facility.mengsk.topbarTodo")}</Todo>}
      <p className="facility__caption">
        {fillNodes(t("facility.mengsk.ownedSummary"), view.ownedPolicies.length, view.totalCatalogCount,
          view.floorsDone, view.nextDraftIn, view.pendingCount)}
      </p>
      <ul className="facility__policy-owned">
        {view.ownedPolicies.map((card) => (
          <li key={card.id}>
            <Button
              className={`facility__policy-owned-card${card.equipped || card.id === pending ? " is-active" : ""}`}
              style={{ ["--slot" as string]: swatch(card.color) }}
              disabled={locked}
              aria-pressed={card.id === pending}
              title={card.desc}
              onClick={() => setPending((current) => (current === card.id ? null : card.id))}
            >
              <b>{card.zh}</b>
              <em>{card.rarity} · {card.slotName ?? ""}{card.id === pending ? t("facility.mengsk.draftPending") : card.equipped ? t("facility.mengsk.draftEquipped") : ""}</em>
            </Button>
          </li>
        ))}
      </ul>
      {tip.card}
    </div>
  );
}
