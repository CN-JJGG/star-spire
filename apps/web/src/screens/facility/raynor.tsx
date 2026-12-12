import { highlightDescription } from "../../ui/textHighlights";
import { useRef, type ReactNode } from "react";
import { AssetImage } from "../../ui/AssetImage";
import {
  Button,
  Card,
  Chip,
  CommanderArt,
  EmptyState,
  Grid,
  OfferGrid,
  Plate,
  Reveal,
  SectionHeader,
  Stack,
  Stat,
  Tabs,
} from "../../ui/commander";
import type { BountyBoard, BountyRow, RaynorProps } from "./types";
import "./raynor.css";

/**
 * Facility.cs:239-374 —— 雷诺：两枚页签（佣兵事务所 / 悬赏栏）。
 *
 * 设计意图：这一屏是一块**雇佣兵合同板**。第一眼看到的是右侧的雷诺全身立绘和左侧钉着的合同；
 * 视觉重心在合同本身（火漆印难度、星级绶带、虚线以下的条款与金额）；信息分三层——
 * 页签与简报（现在能做什么）→ 合同 / 货架（逐条的决定）→ 记录（已经发生了什么）。
 * 交互控件全部来自 ui/commander；本文件只写合同卡这类展示件，颜色在 raynor.css 里取令牌。
 */

const MINERAL = "theme/Blizzard/Factions/icon_minerals.png";

/** Facility.cs:298 —— ★ 的个数就是难度星级（1~5）；空位用弱色补齐，星级一眼可数 */
function Stars({ tier }: { tier: number }) {
  return (
    <span className="ry-stars" data-hot={tier >= 4 ? "true" : undefined} title={"难度 " + tier + " 星"}>
      {"★".repeat(tier)}
      <i>{"★".repeat(5 - tier)}</i>
    </span>
  );
}

/** 难度徽记：五档真实美术（暴雪原版的难度图标），按星级取，钉在合同右上角 */
const TIER_ART = ["veryeasy", "easy", "medium", "hard", "veryhard"];
function Seal({ tier }: { tier: number }) {
  return <AssetImage path={"theme/Blizzard/ui_glues_icons_gamemode_difficulty_" + TIER_ART[tier - 1] + ".png"} className="ry-seal" fit="contain" />;
}

/** 金额：矿图标 + 数字（与货架卡片同一套 ck-price 写法） */
function Cost({ value }: { value: number | string }) {
  return (
    <span className="ck-price">
      <AssetImage path={MINERAL} width={14} height={14} />
      {value}
    </span>
  );
}

/** 条款里的一格：标签 + 数值 */
function Term({ label, tone, align, children }: { label: string; tone?: "ok" | "danger" | "mute"; align?: "right"; children: ReactNode }) {
  return (
    <div className="ry-term" data-tone={tone} data-align={align}>
      <span className="ck-stat-label">{label}</span>
      <span className="ry-term-value">{children}</span>
    </div>
  );
}

/** Facility.cs:286-314 —— 一份执行中的合同（钉在板顶） */
function ActiveContract({ row, running, onCancel }: { row: BountyRow; running: boolean; onCancel: (id: string) => void }) {
  const tier = Math.min(5, Math.max(1, row.tier));
  const paid = row.penalties_paid ?? 0;
  return (
    <Card tone="raised" stripe="var(--ck-gold)">
      <div className="ry-contract-top">
        <Stars tier={tier} />
        <span className="ry-contract-marks">
          <Chip tone="gold">进行中</Chip>
          <Seal tier={tier} />
        </span>
      </div>
      <div className="ry-contract-title">{row.title}</div>
      <p className="ry-contract-desc">{highlightDescription(row.description)}</p>
      <div className="ry-terms">
        <Term label="赏金" tone="ok">
          {row.reward.label}
        </Term>
        <Term label="单次违约金" tone="danger" align="right">
          <Cost value={row.penalty} />
        </Term>
        <Term label="违约记录" tone={paid > 0 ? "danger" : "mute"} align="right">
          {paid > 0 ? "已违约 " + paid + " 次" : "无"}
        </Term>
      </div>
      <div className="ck-card-foot">
        <Button variant="danger" block disabled={running} onClick={() => onCancel(row.id)}>
          {"支付退约金 (" + row.cancel_fee + " 军费)"}
        </Button>
      </div>
    </Card>
  );
}

/** Facility.cs:331-360 —— 榜单上的一份待签告示 */
function Contract({
  row,
  running,
  full,
  onAccept,
}: {
  row: BountyRow;
  running: boolean;
  full: boolean;
  onAccept: (id: string) => void;
}) {
  const tier = Math.min(5, Math.max(1, row.tier));
  return (
    <Card stripe={tier >= 4 ? "var(--ck-danger)" : "var(--ck-gold)"} interactive>
      <div className="ry-contract-top">
        <Stars tier={tier} />
        <Seal tier={tier} />
      </div>
      <div className="ry-contract-title">{row.title}</div>
      <p className="ry-contract-desc">{highlightDescription(row.description)}</p>
      <div className="ry-terms">
        <Term label="奖励" tone="ok">
          {row.reward.label}
        </Term>
        <Term label="违约金" tone="danger" align="right">
          <Cost value={row.penalty} />
        </Term>
        <Term label="退约金" align="right">
          <Cost value={row.cancel_fee} />
        </Term>
      </div>
      <div className="ck-card-foot">
        <Button variant="primary" block disabled={running || full} onClick={() => onAccept(row.id)}>
          {full ? "悬赏栏已满" : "接取悬赏"}
        </Button>
      </div>
    </Card>
  );
}

/** 板上的空位：名额还剩几个就画几个 */
function EmptySlot() {
  return (
    <Card tone="ghost" className="ry-slot" hoverSound={null}>
      <span className="ry-slot-mark">空位</span>
      <span className="ck-card-text">从下方榜单接取一份悬赏，钉在这里。</span>
    </Card>
  );
}

/** 货架列宽：三件排三列，四件排四列（后端每场胜利刷新四件） */
const shelfMin = (count: number): number => (count >= 4 ? 270 : 300);

/** 佣兵事务所页签：军械架两层（部署权限 / 科技研发） */
function OfficeView({ frame, running, onBuy }: { frame: RaynorProps["frame"]; running: boolean; onBuy: (token: string) => void }) {
  const readyPermissions = frame.permissions.filter((row) => row.eligible).length;
  const readyOffers = frame.offers.filter((row) => row.eligible).length;
  return (
    <>
      <Reveal index={0}>
        <Stack>
          <SectionHeader
            title="人类佣兵 · 部署权限"
            sub={"永久雇佣合约 · 可解锁 " + readyPermissions + " / " + frame.permissions.length}
          />
          <OfferGrid rows={frame.permissions} min={shelfMin(frame.permissions.length)} compact running={running} onBuy={onBuy} />
        </Stack>
      </Reveal>
      <Reveal index={1}>
        <Stack>
          <SectionHeader
            title="佣兵科技研发"
            sub={"每场战斗胜利后更新 · 可购买 " + readyOffers + " / " + frame.offers.length}
          />
          <OfferGrid rows={frame.offers} min={shelfMin(frame.offers.length)} running={running} onBuy={onBuy} />
        </Stack>
      </Reveal>
    </>
  );
}

/** Facility.cs:270-373 —— 悬赏栏页签：执行中的合同 → 今日榜单 → 记录 */
function BoardView({ bounty, running, send }: { bounty: BountyBoard; running: boolean; send: RaynorProps["send"] }) {
  const active = bounty.active;
  const full = active.length >= bounty.maxActive;
  const slots = Math.max(0, bounty.maxActive - active.length);
  return (
    <>
      <Reveal index={0}>
        <Stack>
          <SectionHeader
            title={"执行中的悬赏 (" + active.length + "/" + bounty.maxActive + ")"}
            sub="需在下一场战斗内完成，未完成将扣除违约金并延续至下一关"
          />
          <Grid min={320}>
            {active.map((row) => (
              <ActiveContract key={row.id} row={row} running={running} onCancel={(id) => send({ action: "bounty_cancel", id })} />
            ))}
            {Array.from({ length: slots }, (_, i) => (
              <EmptySlot key={"slot" + i} />
            ))}
          </Grid>
        </Stack>
      </Reveal>
      <Reveal index={1}>
        <Stack>
          <SectionHeader
            title="今日悬赏榜单"
            sub="每场胜利自动刷新 · 难度 1~5 星"
            right={
              <Button
                disabled={running || !bounty.canRefresh}
                title={bounty.canRefresh ? undefined : "军费不足，无法刷新榜单"}
                onClick={() => send({ action: "bounty_refresh" })}
              >
                {"刷新榜单 (" + bounty.refreshCost + " 军费)"}
              </Button>
            }
          />
          {bounty.board.length === 0 ? (
            <EmptyState text="今日榜单已空，刷新一次换一批。" />
          ) : (
            <Grid min={320}>
              {bounty.board.map((row) => (
                <Contract key={row.id} row={row} running={running} full={full} onAccept={(id) => send({ action: "bounty_accept", id })} />
              ))}
            </Grid>
          )}
        </Stack>
      </Reveal>
      {bounty.history.length > 0 ? (
        <Reveal index={2}>
          <Stack>
            <SectionHeader title="最近悬赏记录" sub="最近 6 条结算" />
            <Plate tone="ghost">
              <div className="ry-log">
                {bounty.history.map((line, i) => (
                  <span key={line + i} className="ry-log-line">
                    <i className="ry-log-dot" aria-hidden="true" />
                    {line}
                  </span>
                ))}
              </div>
            </Plate>
          </Stack>
        </Reveal>
      ) : null}
    </>
  );
}

export function RaynorFacility({ frame, running, send, tabs, onTabs }: RaynorProps) {
  /** Facility.cs:239 raynorBountyTab —— 状态在设施屏上（BridgeWindow 的实例字段），进出设施不重置 */
  const bountyTab = tabs.bounty;
  // facility.py:112-114 —— bounty 键一定在，抓取失败时值是 null（那是「后端取不到」，不是「缺字段」）
  const bounty = frame.bounty as BountyBoard | null;
  const activeCount = bounty?.active.length ?? 0;
  const maxActive = bounty?.maxActive ?? 2;
  const scroll = useRef<HTMLDivElement>(null);
  const select = (next: boolean) => {
    onTabs({ ...tabs, bounty: next });
    // Facility.cs:254 —— 换页签后回到顶部
    scroll.current?.scrollTo({ top: 0 });
  };
  const buy = (token: string) => send({ action: "facility_buy", token });
  const readyPermissions = frame.permissions.filter((row) => row.eligible).length;
  const readyOffers = frame.offers.filter((row) => row.eligible).length;
  const showBoard = bountyTab && bounty !== null;

  return (
    <div className="ry-stage">
      <div className="ry-main">
        <div className="ry-head">
          <Tabs
            ariaLabel="雷诺设施"
            value={bountyTab ? "bounty" : "office"}
            onChange={(key) => select(key === "bounty")}
            items={[
              { key: "office", label: "佣兵事务所" },
              { key: "bounty", label: "悬赏栏 (" + activeCount + "/" + maxActive + ")" },
            ]}
          />
        </div>
        <div className="ry-scroll" ref={scroll}>
          {/* key 让两枚页签各自重新挂载：分块进场在切换时重播 */}
          {showBoard && bounty ? (
            <div key="bounty" role="tabpanel" className="ck-stack">
              <BoardView bounty={bounty} running={running} send={send} />
            </div>
          ) : (
            <div key="office" role="tabpanel" className="ck-stack">
              <OfficeView frame={frame} running={running} onBuy={buy} />
            </div>
          )}
        </div>
      </div>
      <aside className="ry-side">
        <AssetImage path="assets/planets/planetview_marsaradiffuse2.png" className="ry-planet" fit="contain" />
        <CommanderArt id="raynor" height="auto" bust />
        <Plate tone="raised" className="ry-brief">
          {showBoard && bounty ? (
            <>
              <Stat
                label="合同名额"
                value={activeCount + " / " + maxActive}
                tone={activeCount >= maxActive ? "gold" : undefined}
                hint={activeCount >= maxActive ? "已满" : "还可接 " + (maxActive - activeCount) + " 份"}
              />
              <Stat label="刷新榜单" value={<Cost value={bounty.refreshCost} />} hint={bounty.canRefresh ? "随时可刷新" : "军费不足"} />
            </>
          ) : (
            <>
              <Stat
                label="部署权限"
                value={readyPermissions + " / " + frame.permissions.length}
                tone={readyPermissions > 0 ? "accent" : undefined}
                hint="可解锁"
              />
              <Stat
                label="科技研发"
                value={readyOffers + " / " + frame.offers.length}
                tone={readyOffers > 0 ? "accent" : undefined}
                hint="可购买"
              />
            </>
          )}
        </Plate>
      </aside>
    </div>
  );
}
