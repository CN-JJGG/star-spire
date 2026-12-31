import { ContactPortrait } from "../../ui/ContactPortrait";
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

} from "../../ui/commander";
import type { BountyBoard, BountyRow, RaynorProps } from "./types";
import "./raynor.css";
import { Cantina, type Market } from "./Cantina";

const MINERAL = "theme/Blizzard/Factions/icon_minerals.png";

/**
 * facility.py:104-114 的 running 同时覆盖「关卡正在启动」与「本关已开战」（session.py:546/566），
 * 这两种情况下悬赏的接取 / 取消 / 刷新都会被后端拒绝：按钮一律禁用，这里把原因与解锁条件说清楚。
 */
const LOCKED_NOTE = "本关已开始或正在启动，悬赏操作暂停；完成本关并进入下一层后可继续接取、取消与刷新悬赏。";
/** 禁用按钮的悬停说明：同一句原因 + 解锁条件，末尾带上被暂停的那个动作 */
const lockedTitle = (what: string) => "本关已开始或正在启动，无法" + what + "；完成本关并进入下一层后恢复";

/** running 时的锁定说明条（只在 running 时渲染，非 running 不留空位） */
function LockNotice() {
  return (
    <div className="ry-lock" role="status" aria-live="polite">
      <Chip tone="gold">悬赏操作暂停</Chip>
      <span className="ry-lock-text">{LOCKED_NOTE}</span>
    </div>
  );
}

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
      {row.contact && <div className="ry-client"><span className="ry-contact-label">{row.portrait && <ContactPortrait avatar id={row.portrait}/>}{row.contact}</span><Chip tone="ok">好感度 +{row.trust}</Chip></div>}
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
        <Button variant="danger" block disabled={running} title={running ? lockedTitle("取消悬赏") : undefined} onClick={() => onCancel(row.id)}>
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
      {row.contact && <div className="ry-client"><span className="ry-contact-label">{row.portrait && <ContactPortrait avatar id={row.portrait}/>}{row.contact}</span><Chip tone="ok">好感度 +{row.trust}</Chip></div>}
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
        <Button
          variant="primary"
          block
          disabled={running || full}
          title={running ? lockedTitle("接取悬赏") : full ? "悬赏栏已满" : undefined}
          onClick={() => onAccept(row.id)}
        >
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
          {running ? <LockNotice /> : null}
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
                title={running ? lockedTitle("刷新榜单") : bounty.canRefresh ? undefined : "军费不足，无法刷新榜单"}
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

export function RaynorFacility({ frame, running, send, panel }: RaynorProps & {panel?:string}) {
  const bountyTab = panel === "bounty";
  const bounty = frame.bounty as BountyBoard | null;
  const activeCount = bounty?.active.length ?? 0;
  const maxActive = bounty?.maxActive ?? 2;
  const scroll = useRef<HTMLDivElement>(null);
  const buy = (token: string) => send({ action: "facility_buy", token });
  const readyPermissions = frame.permissions.filter((row) => row.eligible).length;
  const readyOffers = frame.offers.filter((row) => row.eligible).length;
  const showBoard = bountyTab && bounty !== null;
  if (panel === "cantina") return <Cantina data={(frame as typeof frame & { cantina?:Market }).cantina} buy={buy} running={!!running}/>;
  if (bountyTab && !bounty) return <EmptyState text="悬赏数据暂不可用" />;

  return (
    <div className="ry-stage">
      <div className="ry-main">
        <div className="ry-head">
          <SectionHeader title={bountyTab ? "游骑兵委托中心" : "人类佣兵"} sub={bountyTab ? "每颗星获得 2 点好感度。酒吧指定委托额外 +2。" : "签订部署合同，研发专属科技"} />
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
