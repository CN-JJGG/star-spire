import { makeStyles } from "@fluentui/react-components";
import { deck } from "../../audio";
import type { Action } from "../../protocol/actions";
import { FactionButton, OfferPane, SectionHeader, TabRow, TwoPane } from "./parts";
import type { BountyBoard, BountyRow, RaynorProps } from "./types";

/** Facility.cs:298 —— ★ 的个数就是难度星级（1~5） */
function stars(tier: number): string {
  return "★".repeat(Math.min(5, Math.max(1, tier)));
}

const useStyles = makeStyles({
  /** Facility.cs:321-327 —— 榜单标题 + 右停靠的刷新钮 */
  boardBar: { display: "flex", alignItems: "center", margin: "4px 4px 4px 0" },
  boardTitle: { flex: 1, minWidth: 0 },
  /** Facility.cs:304-313 —— 执行中的悬赏：金边 + 深底 */
  activeCard: {
    margin: "4px",
    padding: "10px 12px",
    border: "1.2px solid #FFD700",
    borderRadius: "4px",
    background: "rgba(22, 34, 52, 0.745)",
  },
  /** Facility.cs:350-359 —— 榜单卡：阵营色细边 */
  boardCard: {
    margin: "4px",
    padding: "10px 12px",
    border: "1px solid",
    borderRadius: "4px",
    background: "rgba(14, 24, 38, 0.686)",
  },
  activeGrid: { display: "grid", alignItems: "stretch" },
  boardGrid: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", margin: "0 0 10px" },
  history: { margin: "0 8px 8px" },
  /** 页签是 UniformGrid 的格子，按钮默认 inline-flex 会按内容缩；撑满格子（Facility.cs:243-249） */
  // 不撑满格子：原版两枚页签是内容宽（撑满会变成 260 宽的横条）
  tabButton: { width: "auto" },
});

/** Facility.cs:286-314 —— 一条执行中的悬赏 */
function ActiveBounty({
  row,
  prefix,
  running,
  send,
}: {
  row: BountyRow;
  prefix: string;
  running: boolean;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  const paid = row.penalties_paid ?? 0;
  return (
    <div className={s.activeCard}>
      <span style={{ display: "block", fontSize: "15.5px", fontWeight: 700, color: "#FFD700", whiteSpace: "pre-wrap" }}>
        {stars(row.tier) + "  " + row.title}
      </span>
      <span style={{ display: "block", margin: "6px 0", fontSize: "13px", color: "#FFFFFF", whiteSpace: "pre-wrap" }}>
        {row.description}
      </span>
      <span style={{ display: "block", fontSize: "13px", color: "#7DEBA5", whiteSpace: "pre-wrap" }}>
        {"赏金：" + row.reward.label}
      </span>
      <span style={{ display: "block", margin: "3px 0 8px", fontSize: "12.5px", color: "#FFA078" }}>
        {"单次违约金：" + row.penalty + " 军费" + (paid > 0 ? "（已违约 " + paid + " 次）" : "")}
      </span>
      <FactionButton
        prefix={prefix}
        disabled={running}
        onClick={() => {
          deck.click("Navigation"); // Facility.cs:302
          send({ action: "bounty_cancel", id: row.id });
        }}
      >
        {"支付退约金 (" + row.cancel_fee + " 军费)"}
      </FactionButton>
    </div>
  );
}

/** Facility.cs:331-360 —— 榜单上的一条 */
function BoardBounty({
  row,
  accent,
  prefix,
  running,
  full,
  send,
}: {
  row: BountyRow;
  accent: string;
  prefix: string;
  running: boolean;
  full: boolean;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  return (
    <div className={s.boardCard} style={{ borderColor: accent }}>
      <span style={{ display: "block", fontSize: "14px", fontWeight: 700, color: row.tier >= 4 ? "#FF4500" : "#FFD700" }}>
        {stars(row.tier)}
      </span>
      <span style={{ display: "block", margin: "2px 0 6px", fontSize: "15.5px", fontWeight: 700, color: "#FFFFFF", whiteSpace: "pre-wrap" }}>
        {row.title}
      </span>
      <span style={{ display: "block", margin: "0 0 8px", fontSize: "13px", color: "#D2DEEC", whiteSpace: "pre-wrap" }}>
        {row.description}
      </span>
      <span style={{ display: "block", fontSize: "13px", fontWeight: 600, color: "#7DEBA5", whiteSpace: "pre-wrap" }}>
        {"奖励：" + row.reward.label}
      </span>
      <span style={{ display: "block", margin: "3px 0 10px", fontSize: "12px", color: "#F0AF82" }}>
        {"违约金：" + row.penalty + "｜退约金：" + row.cancel_fee}
      </span>
      <FactionButton
        prefix={prefix}
        disabled={running || full}
        onClick={() => {
          deck.click("Navigation"); // Facility.cs:348
          send({ action: "bounty_accept", id: row.id });
        }}
      >
        {full ? "悬赏栏已满" : "接取悬赏"}
      </FactionButton>
    </div>
  );
}

/** Facility.cs:270-373 —— 悬赏栏页签的全部内容 */
function BountyBoardView({
  bounty,
  accent,
  prefix,
  running,
  send,
}: {
  bounty: BountyBoard;
  accent: string;
  prefix: string;
  running: boolean;
  send: (action: Action) => void;
}) {
  const s = useStyles();
  const active = bounty.active;
  const maxActive = bounty.maxActive;
  const full = active.length >= maxActive;
  return (
    <>
      <SectionHeader
        title={"执行中的悬赏 (" + active.length + "/" + maxActive + ")"}
        accent={accent}
        subtitle="需在下一场战斗内完成，未完成将扣除违约金并延续至下一关"
      />
      {active.length === 0 ? (
        <span style={{ display: "block", margin: "2px 8px 12px", fontSize: "13.5px", color: "#A0AFC3" }}>
          当前未接取任何悬赏。可从下方悬赏榜单中选择接取（最多同时持有 2 份）。
        </span>
      ) : (
        <div
          className={s.activeGrid}
          style={{
            gridTemplateColumns: "repeat(" + Math.max(1, Math.min(2, active.length)) + ", minmax(0, 1fr))",
            marginBottom: "10px",
          }}
        >
          {active.map((row) => (
            <ActiveBounty key={row.id} row={row} prefix={prefix} running={running} send={send} />
          ))}
        </div>
      )}
      <div className={s.boardBar}>
        <div className={s.boardTitle}>
          <SectionHeader title="今日悬赏榜单" accent={accent} subtitle="每场胜利自动刷新 · 难度 1~5 星" />
        </div>
        <FactionButton
          prefix={prefix}
          disabled={running || !bounty.canRefresh}
          onClick={() => {
            deck.click("Navigation"); // Facility.cs:322
            send({ action: "bounty_refresh" });
          }}
        >
          {"刷新榜单 (" + bounty.refreshCost + " 军费)"}
        </FactionButton>
      </div>
      <div className={s.boardGrid}>
        {bounty.board.map((row) => (
          <BoardBounty key={row.id} row={row} accent={accent} prefix={prefix} running={running} full={full} send={send} />
        ))}
      </div>
      {bounty.history.length > 0 ? (
        <>
          <SectionHeader title="最近悬赏记录" accent={accent} subtitle="" />
          <div className={s.history}>
            {bounty.history.map((line) => (
              <span key={line} style={{ display: "block", margin: "1px 0", fontSize: "12.5px", color: "#B9C8D7", whiteSpace: "pre-wrap" }}>
                {"• " + line}
              </span>
            ))}
          </div>
        </>
      ) : null}
    </>
  );
}

/** Facility.cs:239-374 —— 雷诺：两枚页签（佣兵事务所 / 悬赏栏） */
export function RaynorFacility({ frame, accent, prefix, running, send, tabs, onTabs }: RaynorProps) {
  const s = useStyles();
  /** Facility.cs:239 raynorBountyTab —— 状态在设施屏上（BridgeWindow 的实例字段），进出设施不重置 */
  const bountyTab = tabs.bounty;
  const setBountyTab = (next: boolean) => onTabs({ ...tabs, bounty: next });
  // facility.py:112-114 —— bounty 键一定在，抓取失败时值是 null（那是「后端取不到」，不是「缺字段」）
  const bounty = frame.bounty as BountyBoard | null;
  const activeCount = bounty?.active.length ?? 0;
  const maxActive = bounty?.maxActive ?? 2;
  return (
    <>
      <TabRow>
        <FactionButton prefix={prefix} selected={!bountyTab} className={s.tabButton} onClick={() => setBountyTab(false)}>
          佣兵事务所
        </FactionButton>
        <FactionButton prefix={prefix} selected={bountyTab} className={s.tabButton} onClick={() => setBountyTab(true)}>
          {"悬赏栏 (" + activeCount + "/" + maxActive + ")"}
        </FactionButton>
      </TabRow>
      {!bountyTab || !bounty ? (
        <TwoPane
          leftStars={3.6}
          rightStars={6.4}
          left={
            <OfferPane
              title="人类佣兵 · 部署权限"
              rows={frame.permissions}
              accent={accent}
              prefix={prefix}
              compact={true}
              running={running}
              columns={1}
              subtitle="永久雇佣合约"
              send={send}
            />
          }
          right={
            <OfferPane
              title="佣兵科技研发"
              rows={frame.offers}
              accent={accent}
              prefix={prefix}
              compact={false}
              running={running}
              columns={3}
              subtitle="每场战斗胜利后更新"
              send={send}
            />
          }
        />
      ) : (
        <BountyBoardView bounty={bounty} accent={accent} prefix={prefix} running={running} send={send} />
      )}
    </>
  );
}
