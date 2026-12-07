import type { Bounty, BountyFrame, FactionRow, ShellFrame, TraitRow } from "../../protocol/events";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card as BountyCard, CardGrid, Empty } from "../../ui/blocks";
import { t, type Key } from "../../i18n";
import { QuoteList, SectionCard, fill, fillNodes, quoteRows } from "./parts";
import { MengskPanels } from "./Mengsk";

/**
 * 指挥官设施的各条分支 —— 三块子面板。
 * Kivy 源：
 * - raynor / mengsk：facility.py 的 snapshot（permissions 用 quote_row，价格 400 / royal_permission_price）。
 * - mengsk 财政：slay_mengsk_statecraft.ui_snapshot 的四档预算（皇家卫队/冲锋队/治安/税收）与 9 级档位。
 * - kerrigan / stukov：kerrigan_build 的 level/levelCap/remaining + TRAITS 六项。
 * - artanis：unity() 的 FACTIONS 四阵营。
 * - 军需品：facility.py 的 offers。
 * 三个分支的数值全部来自 facility.snapshot() 的真字段；帧里没有就显示空态，不补 0。
 * 文案照抄 Kivy / facility.py 的状态串。
 */

type Props = { frame: ShellFrame; locked: boolean };

export function CommanderPanels({ frame, locked }: Props) {
  switch (frame.commander) {
    case "kerrigan": return <KerriganPanels frame={frame} locked={locked} />;
    case "artanis": return <ArtanisPanels frame={frame} locked={locked} />;
    case "mengsk": return <MengskPanels frame={frame} locked={locked} />;
    case "stukov": return <StukovPanels frame={frame} locked={locked} />;
    default: return <RaynorPanels frame={frame} locked={locked} />;
  }
}

/** 底部通栏的服务行；带军需品的分支（mengsk / dehaka）把 offers 也并进来。 */
export function Services({ frame, locked, includeOffers }: Props & { includeOffers: boolean }) {
  const rows = includeOffers ? [...(frame.services ?? []), ...(frame.offers ?? [])] : (frame.services ?? []);
  if (!quoteRows(rows).length) return null;
  // 德哈卡这一栏就是退场设施页的简易串（_kivy_legacy/slay_primal_desktop.py:95「德哈卡科技 · 军费 N」）。
  const dehaka = includeOffers && frame.commander === "dehaka";
  return (
    <SectionCard
      title={dehaka
        ? fill(t("facility.dehakaTech"), frame.credits)
        : includeOffers ? t("facility.suppliesAndServices") : t("facility.services")}
      note={fill(t("facility.itemsNote"), quoteRows(rows).length)}
      actions={null}
    >
      <QuoteList list={rows} locked={locked} />
    </SectionCard>
  );
}

const num = (value: unknown) => (typeof value === "number" ? value : undefined);
const signed = (value: number) => `${value > 0 ? "+" : ""}${value}`;

function levelNote(frame: ShellFrame): string | undefined {
  const remaining = num(frame.remaining);
  return remaining == null ? undefined : fill(t("facility.levelRemaining"), remaining);
}

function factionNote(frame: ShellFrame): string | undefined {
  const factions = frame.factions ?? [];
  return factions.length ? fill(t("facility.factionTotal"), factions.reduce((sum, row) => sum + row.count, 0)) : undefined;
}

function cultureNote(frame: ShellFrame): string | undefined {
  if (frame.used == null || frame.capacity == null || frame.fee == null) return undefined;
  return fill(t("facility.cultureNote"), frame.used, frame.capacity, frame.fee);
}

/**
 * kerrigan_build 的 level/levelCap/remaining（facility.py:132-136）。
 * 200 级只在凯瑞甘拿到 overmind_sequence 时出现（slay_overmind.py:27-28）。
 */
function LevelStats({ frame }: { frame: ShellFrame }) {
  const level = num(frame.level);
  const cap = num(frame.levelCap);
  if (level == null || cap == null) return <Empty text={t("facility.noLevelData")} />;
  return (
    <div className="facility__stats">
      <span><i>{t("facility.levelCurrent")}</i><b>{level}</b></span>
      <span><i>{t("facility.levelCap")}</i><b>{cap}</b></span>
      {frame.remaining == null ? null : <span><i>{t("facility.levelFree")}</i><b>{frame.remaining}</b></span>}
    </div>
  );
}

/**
 * TRAITS 六项：points 已投、step 每点、delta 当前增量、add 还能加（facility.py:134-141）。
 * 加点/洗点发 allocate：后端读 key（TRAITS 的键或 "reset"）与 step（±1），
 * 上下限判定在 facility.py:218-230 —— 剩余点数为 0 或攻速已 14 点时加不上，0 点减不了。
 */
function TraitList({ frame, locked }: { frame: ShellFrame; locked: boolean }) {
  const traits: TraitRow[] = frame.traits ?? [];
  if (!traits.length) return <Empty text={t("facility.noTraitData")} />;
  const spend = (key: string, step: number) => send({ action: "allocate", key, step });
  return (
    <>
      <ul className="facility__traits">
        {traits.map((row) => (
          <li key={row.key} className={row.add ? "facility__trait" : "facility__trait facility__trait--max"}>
            <b>{row.name}</b>
            <span>{fillNodes(t("facility.traitPerPoint"), signed(row.step))}</span>
            <span>{fillNodes(t("facility.traitSpent"), row.points, signed(row.delta))}</span>
            <span className="facility__trait-actions">
              <Button aria-label={fill(t("facility.traitMinus"), row.name)} disabled={locked || row.points <= 0} onClick={() => spend(row.key, -1)}>
                −
              </Button>
              <Button aria-label={fill(t("facility.traitPlus"), row.name)} disabled={locked || !row.add} onClick={() => spend(row.key, 1)}>
                ＋
              </Button>
            </span>
          </li>
        ))}
      </ul>
      {/* reset 分支（facility.py:223）不看 step；传 0 只因为协议里 step 是数字。 */}
      <Button
        className="facility__trait-reset"
        disabled={locked || !traits.some((row) => row.points > 0)}
        onClick={() => spend("reset", 0)}
      >
        {t("facility.traitReset")}
      </Button>
    </>
  );
}

/** unity() 的四阵营：count 兵种数、bonus 全军增益（facility.py:137-140）。 */
function FactionList({ frame }: { frame: ShellFrame }) {
  const factions: FactionRow[] = frame.factions ?? [];
  if (!factions.length) return <Empty text={t("facility.noFactionData")} />;
  return (
    <ul className="facility__factions">
      {factions.map((row) => (
        <li key={row.key} className="facility__faction">
          <b>{row.name}</b>
          <span>{fillNodes(t("facility.factionCount"), row.count)}</span>
          {/* 净化者的增益是护甲值（不带 %），其余按百分比：slay_commanders.py:155-156 unity_description。 */}
          <span className="facility__faction-bonus">{signed(row.bonus)}{row.key === "purifier" ? "" : "%"}</span>
        </li>
      ))}
    </ul>
  );
}

function RaynorPanels({ frame, locked }: Props) {
  return (
    <>
      <SectionCard title={t("facility.permissions.merc")} note={fill(t("facility.itemsNote"), quoteRows(frame.permissions).length)}>
        <QuoteList list={frame.permissions} locked={locked} empty={t("facility.noPermissions.merc")} />
      </SectionCard>
      <BountyPanel frame={frame} locked={locked} />
      <SectionCard title={t("facility.supplies")} note={fill(t("facility.itemsNote"), quoteRows(frame.offers).length)}>
        <QuoteList list={frame.offers} locked={locked} empty={t("facility.noSupplies")} />
      </SectionCard>
    </>
  );
}

/** slay_raynor_bounty._make_bounty 的七种目标；标题本身已带目标数，这里只补类别。 */
const BOUNTY_KINDS: Record<string, Key> = {
  speedrun: "facility.bounty.kind.speedrun",
  kill_any: "facility.bounty.kind.kill_any",
  kill_armored: "facility.bounty.kind.kill_armored",
  kill_structure: "facility.bounty.kind.kill_structure",
  collect_minerals: "facility.bounty.kind.collect_minerals",
  max_losses: "facility.bounty.kind.max_losses",
  boss_hunt: "facility.bounty.kind.boss_hunt",
};

/** 认不出的目标类别原样显示（kind 是后端帧字段）。 */
const bountyKind = (kind: string): string => {
  const key = BOUNTY_KINDS[kind];
  return key ? t(key) : kind;
};

const tierStars = (tier: number) => "★".repeat(Math.max(1, Math.min(5, Math.trunc(tier) || 1)));

/**
 * 雷诺悬赏板：slay_raynor_bounty.snapshot（maxActive/refreshCost/canRefresh/active/board/history）。
 * 动作名与后端 actions/facility.py 的 bounty() 分支一一对应；满员与战斗锁的禁用原因写在按钮 title 上。
 * 注：参考工程里没有悬赏板的 Kivy 面板函数（slay_raynor_bounty.py 只有数据与结算），
 * 分组与按钮文案按 snapshot 的 active/board/history 三段与后端语义定，见汇报。
 */
function BountyPanel({ frame, locked }: Props) {
  const bounty: BountyFrame | null = frame.bounty ?? null;
  if (!bounty) {
    return (
      <SectionCard title={t("facility.bounty.title")}>
        <Empty text={t("facility.bounty.boardClosed")} />
      </SectionCard>
    );
  }

  const active = bounty.active ?? [];
  const board = bounty.board ?? [];
  const history = bounty.history ?? [];
  const full = active.length >= bounty.maxActive;
  const refreshReason = locked
    ? t("facility.bounty.refreshLocked")
    : !bounty.canRefresh
      ? t("facility.bounty.refreshPoor")
      : fill(t("facility.bounty.refreshCost"), bounty.refreshCost);

  return (
    <SectionCard
      title={t("facility.bounty.title")}
      note={fill(t("facility.bounty.summary"), active.length, bounty.maxActive, board.length)}
      actions={
        <Button
          disabled={locked || !bounty.canRefresh}
          title={refreshReason}
          onClick={() => send({ action: "bounty_refresh" })}
        >
          {fillNodes(t("facility.bounty.refreshButton"), bounty.refreshCost)}
        </Button>
      }
    >
      {!bounty.canRefresh && !locked ? (
        <p className="facility__bounty-note">{fillNodes(t("facility.bounty.poorNotice"), bounty.refreshCost)}</p>
      ) : null}

      <p className="facility__bounty-group">{fillNodes(t("facility.bounty.activeHeader"), active.length, bounty.maxActive)}</p>
      <div className="facility__bounty-grid">
        <CardGrid>
          {active.map((row) => <BountyItem key={row.id} row={row} locked={locked} full={full} active />)}
          {active.length === 0 ? <Empty text={t("facility.bounty.emptyActive")} /> : null}
        </CardGrid>
      </div>

      <p className="facility__bounty-group">{fillNodes(t("facility.bounty.boardHeader"), board.length)}</p>
      {full ? (
        <p className="facility__bounty-note">
          {fillNodes(t("facility.bounty.full"), active.length, bounty.maxActive)}
        </p>
      ) : null}
      <div className="facility__bounty-grid">
        <CardGrid>
          {board.map((row) => <BountyItem key={row.id} row={row} locked={locked} full={full} />)}
          {board.length === 0 ? <Empty text={t("facility.bounty.emptyBoard")} /> : null}
        </CardGrid>
      </div>

      {history.length ? (
        <ul className="facility__bounty-history">
          {history.map((line, index) => <li key={`${index}-${line}`}>{line}</li>)}
        </ul>
      ) : <Empty text={t("facility.bounty.emptyHistory")} />}
    </SectionCard>
  );
}

function BountyItem({ row, locked, full, active = false }: { row: Bounty; locked: boolean; full: boolean; active?: boolean }) {
  const reward = row.reward?.label ?? t("facility.bounty.unlabeled");
  const fee = fill(t("facility.bounty.fee"), row.cancel_fee, row.penalty);
  return (
    <BountyCard
      title={row.title}
      desc={
        <>
          <span className="facility__bounty-terms">{fillNodes(t("facility.bounty.reward"), reward)}</span>
          {row.description}
        </>
      }
      meta={`${tierStars(row.tier)} · ${bountyKind(row.kind)}`}
      status={active
        ? (row.penalties_paid ? fill(t("facility.bounty.paid"), row.penalties_paid) : t("facility.bounty.inProgress"))
        : fillNodes(t("facility.bounty.penalty"), row.penalty, row.cancel_fee)}
      actions={active ? (
        <Button
          disabled={locked}
          title={locked ? t("facility.bounty.cancelLocked") : fill(t("facility.bounty.cancelTitle"), fee)}
          onClick={() => send({ action: "bounty_cancel", id: row.id })}
        >
          {t("facility.bounty.cancel")}
        </Button>
      ) : (
        <Button
          variant="primary"
          disabled={locked || full}
          title={locked
            ? t("facility.bounty.acceptLocked")
            : full
              ? t("facility.bounty.acceptFull")
              : fill(t("facility.bounty.acceptTitle"), fee)}
          onClick={() => send({ action: "bounty_accept", id: row.id })}
        >
          {t("facility.bounty.accept")}
        </Button>
      )}
    />
  );
}

function KerriganPanels({ frame, locked }: Props) {
  return (
    <>
      <SectionCard title={t("facility.kerrigan.level")} note={levelNote(frame)}>
        <LevelStats frame={frame} />
      </SectionCard>
      <SectionCard title={t("facility.kerrigan.traits")} note={fill(t("facility.itemsNote"), (frame.traits ?? []).length)}>
        <TraitList frame={frame} locked={locked} />
      </SectionCard>
      <SectionCard title={t("facility.supplies")} note={fill(t("facility.itemsNote"), quoteRows(frame.offers).length)}>
        <QuoteList list={frame.offers} locked={locked} empty={t("facility.noSupplies")} />
      </SectionCard>
    </>
  );
}

function ArtanisPanels({ frame, locked }: Props) {
  return (
    <>
      <SectionCard title={t("facility.artanis.unity")} note={factionNote(frame)}>
        <FactionList frame={frame} />
      </SectionCard>
      <SectionCard title={t("facility.permissions.generic")} note={fill(t("facility.itemsNote"), quoteRows(frame.permissions).length)}>
        <QuoteList list={frame.permissions} locked={locked} empty={t("facility.noPermissions.generic")} />
      </SectionCard>
      <SectionCard title={t("facility.supplies")} note={fill(t("facility.itemsNote"), quoteRows(frame.offers).length)}>
        <QuoteList list={frame.offers} locked={locked} empty={t("facility.noSupplies")} />
      </SectionCard>
    </>
  );
}

function StukovPanels({ frame, locked }: Props) {
  const bonuses = frame.bonuses;
  return (
    <>
      <SectionCard title={t("facility.stukov.culture")} note={cultureNote(frame)}>
        {bonuses ? (
          <div className="facility__stats">
            {/* 换算同 slay_stukov.py:69-75 description：人类 +2% 伤害、异虫 +2% 生命、感染 -3% 训练费（上限 33%）。 */}
            <span><i>{t("facility.stukov.damage")}</i><b>+{bonuses.terran * 2}%</b></span>
            <span><i>{t("facility.stukov.life")}</i><b>+{bonuses.zerg * 2}%</b></span>
            <span><i>{t("facility.stukov.trainCost")}</i><b>-{Math.min(33, bonuses.infested * 3)}%</b></span>
          </div>
        ) : null}
        {bonuses ? (
          <p className="facility__caption">
            {bonuses.enabled ? t("facility.stukov.enabled") : t("facility.stukov.disabled")}
          </p>
        ) : null}
        <QuoteList list={frame.cultures ?? []} locked={locked} empty={t("facility.emptyCultures")} />
      </SectionCard>
      <SectionCard title={t("facility.stukov.hero")} note={levelNote(frame)}>
        <LevelStats frame={frame} />
        <TraitList frame={frame} locked={locked} />
      </SectionCard>
      <SectionCard title={t("facility.supplies")} note={fill(t("facility.itemsNote"), quoteRows(frame.offers).length)}>
        <QuoteList list={frame.offers} locked={locked} empty={t("facility.noSupplies")} />
      </SectionCard>
    </>
  );
}
