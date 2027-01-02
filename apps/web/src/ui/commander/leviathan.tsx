import { useEffect, useRef, useState, type ReactNode } from "react";
import { deck } from "../../audio";
import { ICON_NAMES } from "../../data/asset-index";
import type { BroodMother, DominionPlanet, LeviathanFrame, LevyCommand, Mutation } from "../../protocol/leviathan";
import { AssetImage } from "../AssetImage";
import { OrbitPlanet } from "../OrbitPlanet";
import { overlay } from "../overlay";
import { GameTooltip } from "../primitives";
import { highlightDescription as highlight } from "../textHighlights";
import {
  Button, Card, CommanderBanner, CommanderScope, Grid, ItemIcon,
  Meter, Reveal, SectionHeader, Stack, Stat, Tabs,
} from "./kit";
import { Chip, CommanderArt, Plate } from "./decor";
import { priceTag } from "./offerItem";
import { itemArt, rankColor, rankName } from "./theme";
import "../../styles/leviathan.css";

interface Controls {
  data: LeviathanFrame;
  running: boolean;
  issue: LevyCommand;
  onOpenEvolution?: (queenId: string) => void;
  pointQueens?: { id: string; price: number; open: () => void }[];
}
interface Display { animate: boolean; fps: number }

const branches = ["刀锋之躯", "灵能风暴", "虫群意志", "吞噬进化"];
const wills = ["随机轮换", "侵略虫群", "再生修补", "天空领主", "守护巢群", "疯狂孵化", "灵能共鸣"];
const icons = new Set(ICON_NAMES);
function iconFor(icon: string, fallback = "btn-commander-kerrigan.png") {
  const path = itemArt(icon);
  return icons.has(path.split("/").pop() ?? "") ? path : fallback;
}

function heading(title: string, detail: string) {
  return <><strong>{title}</strong><div className="lv-desc">{highlight(detail)}</div></>;
}

/** 共用浮窗栈处理焦点还原、Esc 和底层禁用。确认沿用打开时的报价版本。 */
function confirmOrder(title: string, description: ReactNode, action: string, execute: () => void) {
  overlay.push({
    title, width: 520, height: 440,
    render: ({ close }) => (
      <CommanderScope id="kerrigan">
        <Stack>
          <div className="lv-desc">{description}</div>
          <div className="lv-actions">
            <Button onClick={close}>取消</Button>
            <Button variant="primary" sound="Upgrade" onClick={() => { close(); execute(); }}>{action}</Button>
          </div>
        </Stack>
      </CommanderScope>
    ),
  });
}

const stages = [
  [0, "逃亡者", "帝国步兵空投"],
  [20, "虫群领袖", "机械化空投与幽灵"],
  [50, "刀锋女王", "皇家卫队参战"],
  [75, "虫群主宰", "针对凯瑞甘的斩首行动"],
  [100, "星区霸主", "帝国全面战争"],
] as const;

const appointed = (queen: BroodMother) => queen.unlocked && queen.active;

function enhanced(data: LeviathanFrame, queen: BroodMother) {
  return appointed(queen) && (data.power >= 50 || queen.marked || data.talents.some(t => t.id === "36" && t.rank > 0));
}

function SwarmOverview({ data, select }: { data: LeviathanFrame; select: (tab: string) => void }) {
  const active = data.queens.filter(appointed);
  const form = data.forms.find(f => f.active);
  const next = stages.find(([threshold]) => data.power < threshold);
  return (
    <div className="lv-overview">
      <Plate className="lv-stage">
        <div className="lv-stage-title">
          <Chip tone="accent">等级 {data.level}</Chip>
          <h2>{form?.name ?? "凯瑞甘"}</h2>
        </div>
        <CommanderArt id="kerrigan" bust className="lv-model" height="100%" />
        <div className="lv-stage-meta">
          <Stat label="已处置星球" value={data.planets.length} />
          <Stat label="星球基因" value={data.genes.length} />
          <Stat label="已学天赋" value={data.talents.filter(t => t.rank > 0).length} />
        </div>
      </Plate>
      <Stack>
        <Plate>
          <SectionHeader title={data.title} sub={next ? "距下一阶段 " + (next[0] - data.power) + " 点霸权" : "最高霸权"} />
          <div className="lv-track">
            {stages.map(([threshold, title, attack]) => (
              <div key={threshold} data-reached={data.power >= threshold} data-current={threshold < (next?.[0] ?? 101) && threshold === stages.filter(([v]) => v <= data.power).at(-1)?.[0]}>
                <b>{threshold} · {title}</b><span>{attack}</span>
              </div>
            ))}
          </div>
          <div className="lv-desc"><strong>帝国围剿　</strong>{highlight(data.threat)}</div>
          {data.next && <div className="lv-desc"><strong>{next ? "下一阶段" : "霸权溢出"}　</strong>{highlight(data.next)}</div>}
        </Plate>
        <SectionHeader title="已任命虫母" sub={active.length + " / " + data.slots}
          right={<Button size="sm" onClick={() => select("council")}>管理议会</Button>} />
        {active.length ? <Grid min={188}>{active.map(q => (
          <GameTooltip key={q.id} content={heading(q.name, q.desc)}>
            <div className="lv-member"><QueenIcon queen={q} /><div><b>{q.name}</b>
              <span>{q.marked || (data.power >= 75 && q.upgraded) ? "终极能力" : enhanced(data, q) ? "强化能力" : "基础能力"}</span>
            </div></div>
          </GameTooltip>
        ))}</Grid> : <Card>尚未任命虫母。进入虫母议会，从已解锁的虫母中选择支援者。</Card>}
        <SectionHeader title="虫群加成" sub={data.bonuses.length + " 项"} />
        {data.bonuses.length ? <Card><div className="lv-bonuses">{data.bonuses.map((b, i) => <div key={i}>{highlight(b)}</div>)}</div></Card> :
          <Card>处置星球、获取基因或提升霸权后，可在这里查看持续加成。</Card>}
        {data.genes.length > 0 && <><SectionHeader title="已吸收基因" />
          <Grid min={220}>{data.genes.map(g => <Card key={g.name}>{heading(g.name, g.desc)}</Card>)}</Grid></>}
      </Stack>
    </div>
  );
}

function queenRank(queen: BroodMother) {
  return queen.quality ? [1, 2, 3, 4, 5].find(rank => rankName(rank) === queen.quality) ?? 1 : 0;
}

function QueenIcon({ queen }: { queen: BroodMother }) {
  return <ItemIcon icon={iconFor(queen.icon, "btn-unit-zerg-queen.png")} quality={queenRank(queen)} size={46} />;
}

const queenRoles: Record<string, string> = {
  "1": "自爆虫潮", "2": "主巢卫队", "3": "利维坦", "4": "空中突袭",
  "5": "全军强化", "6": "坑道突袭", "7": "资源补给", "8": "战场孵化",
};

function CompanyResearch({ data, running, issue }: Controls) {
  const teams = data.research ?? [];
  const [index, choose] = useState(() => Math.max(0, teams.findIndex(t => t.signed)));
  const team = teams[index];
  if (!team) return null;
  const labels = ["签约", "普通", "精良", "稀有", "史诗", "传说"];
  return <Stack>
    <div className="lv-companies">
      {teams.map((t,i) => <button key={t.name} aria-pressed={index === i} onClick={() => choose(i)}>
        <ItemIcon icon={iconFor(t.icon)} size={52} quality={i+2} />
        <span><b>{t.name}</b><small>{t.signed ? "已研究 " + t.options.slice(2).filter(o=>o.active).length + " / 9" : "未签约"}</small></span>
      </button>)}
    </div>
    <div className="lv-contract">
      <div><SectionHeader title={team.name} sub={team.signed ? "合同生效" : "在进化序列签约后解锁"} />
        <div className="lv-desc">每档任选一项即可解锁下一档。双线可混合研究，传说形态战前免费切换。</div></div>
      <div className="lv-row">
        <div className="lv-credit">参战胜利　{team.wins} / 5　每胜抵扣 {team.rate}
          <Meter value={team.wins} max={5} label="参战胜利" /></div>
        <Stat label="本队抵扣" value={team.credit} /><Stat label="军费" value={data.wallet ?? 0} tone="gold" />
      </div>
    </div>
    <div className="lv-strains">
      {team.paths.map(name=><h3 key={name}>{name}</h3>)}
      {team.options.map((node,k)=>{
        const tier=Math.floor(k/2);
        const swap=tier===5 && team.options[21-k].active;
        const action=!team.signed?"未签约":node.active?(tier?"已生效":"随合同获得"):!node.available?"需要"+labels[tier-1]+"科技":swap?"切换形态":node.price?"研究　"+node.price+" 军费":"免费研究";
        return <Card key={node.name} selected={node.active} className="lv-strain">
          <div className="lv-row">
            <span className="lv-grade" style={{color:rankColor(tier || 1)}}>{labels[tier]}</span>
            <b>{node.name}</b>
            {node.available && node.discount>0 && <small>已抵 {node.discount}</small>}
            {node.available ? <Button size="sm" variant="gold" disabled={running || node.price>(data.wallet??0)}
               ariaLabel={node.name+" "+action} onClick={()=>confirmOrder(node.name,
                 <>{highlight(node.desc)}<p>{swap?"替换当前形态，本次免费。":"本队抵扣 "+node.discount+"，实付 "+node.price+" 军费。"}</p></>,
                 swap?"确认切换":"确认研究",()=>issue("research",index+"."+k))}>{action}</Button> : <small>{action}</small>}
          </div>
          <div className="lv-desc">{highlight(node.desc)}</div>
        </Card>
      })}
    </div>
  </Stack>;
}

function Doctrine({data,q,running,issue}:Pick<Controls,"data"|"running"|"issue"> & {q:BroodMother}) {
  const rule=data.doctrines?.[Number(q.id)-1];
  if(!rule)return null;
  const rows=data.specialties?.filter(r=>r[0]===q.id)??[];
  const phases=["基础","中阶","高阶"];
  const studies=Array.isArray(q.doctrine)?q.doctrine:[];
  const mid=studies.filter(s=>s.rank>=1).length;
  const high=studies.filter(s=>s.rank===2).length;
  const active=appointed(q);
  return <div className="lv-doctrine">
    <Button size="sm" ariaLabel={q.name+"兵种进化"} onClick={()=>overlay.push({
      title:q.name+" · 兵种进化", width:1020,height:664,
      render:({close})=> <CommanderScope id="kerrigan">
        <div className="lv-library">
          <div className="lv-row"><QueenIcon queen={q}/><div>
            <strong>{rule[4]}</strong>　<Chip tone={active?"accent":undefined}>{active?"已任命":"未任命"}</Chip>
            <div className="lv-desc">{highlight(rule[5])}</div>
          </div><Button size="sm" onClick={close}>返回</Button></div>
          <div className="lv-traits">
            {rows.map((r,i)=>{
              const rank=studies[i]?.rank??0;
              const live=active?(studies[i]?.live??0):-1;
              return <section key={r[1]}>
              <h3>{r[1]}</h3>
              {phases.map((label,j)=><div key={j} className="lv-perk" data-live={j<=live}>
                <header><small>{label} · {j<=live?"生效":j<=rank?"未激活":"未研发"}</small><b>{r[2+2*j]}</b></header>
                {j>rank && data.doctrineCosts && <aside>{data.doctrineCosts[j-1][0]} 军费 + {data.doctrineCosts[j-1][1]} {j===1?"异变点":"进化点"}</aside>}
                <div>{highlight(r[3+2*j])}</div>
                {j===1&&r[8]&&<aside>{r[8]}　{r[9]}</aside>}
              </div>)}
            </section>})}
          </div>
        </div>
      </CommanderScope>
    })}>{rule[4]}　·　兵种进化</Button>
    {studies.length && q.unlocked ? <div className="lv-study">
      <div className="lv-study-count">
        <span>中阶 {mid}/{studies.length}</span><span>高阶 {high}/{studies.length}</span>
      </div>
      {rows.map((row,i)=>{
        const study=studies[i];
        if(!study)return null;
        const {rank,live,credits,points}=study;
        const price=`${credits} 军费 + ${points} ${rank?"进化点":"异变点"}`;
        const gate=!active?"需要任命":rank===0?"需要强化能力":mid<studies.length?"需全部中阶":"需要终极能力";
        const deficit=(data.wallet??0)<credits?"军费不足":rank?"进化点不足":"异变点不足";
        const title=row[4+2*rank];
        return <div className="lv-study-unit" key={study.id}>
          <div><b>{row[1]}</b>
            <div className="lv-study-path">
              {phases.map((phase,j)=><span key={j} data-state={active&&j<=live?"live":j<=rank?"owned":"locked"}>{phase}</span>)}
            </div>
            {rank<2 && <small>{price}</small>}
          </div>
          {rank===2?<small>{active&&live===2?"已完成":!active?"待任命":"待终极能力"}</small>:
            <Button size="sm" variant="gold" disabled={running||!study.available}
              ariaLabel={q.name+" · "+row[1]+" · 研发"+phases[rank+1]+" · "+price}
              onClick={()=>confirmOrder(q.name+" · "+row[1]+" · "+phases[rank+1],
                heading(title+"　"+price, row[5+2*rank]+"  撤下虫母或重置天赋后保留研发进度，所花点数不返还。"+
                  (rank?"进化点从凯瑞甘未分配的属性点中扣除。":"")),
                "确认研发",()=>issue("specialty",study.id))}>
              {study.available?"研发"+phases[rank+1]:!study.eligible?gate:deficit}
            </Button>}
        </div>;
      })}
    </div>:<small>{rows.map(r=>r[1]).join("、")}</small>}
  </div>;
}

function Council({ data, running, issue, onOpenEvolution, pointQueens }: Controls) {
  const count = data.queens.filter(appointed).length;
  const unlocked = data.queens.filter(q => q.unlocked).length;
  const full = count >= data.slots;
  const canSetWill = data.queens.some(q => q.id === "5" && appointed(q) && (q.marked || (q.upgraded && data.power >= 75)));
  return (
    <Stack>
      <SectionHeader title="虫母议会" sub={`已任命 ${count} / ${data.slots}　已解锁 ${unlocked} / ${data.queens.length}`} />
      <div className="lv-desc lv-council-guide">
        {data.doctrines && <div>常规部队　<strong>{!count?"任命虫母后生效":data.power>=75?"生命 +20%　武器伤害 +16%　护甲 +1":data.power>=50?"生命 +15%　武器伤害 +12%":"生命 +10%　武器伤害 +8%"}</strong>　多位虫母同时在任时只生效一次。</div>}
        <div>扎加拉初始解锁。其他虫母可在<strong>进化序列</strong>用军费招募，或在<strong>点数商店</strong>用属性点招募。{full && count < unlocked ? "席位已满，先撤下一位虫母即可换人。" : "战斗外可自由任免。"}</div>
        <div>霸权达到 50 或掌握万虫之母时，在任虫母获得强化。达到 75 可花费 2 点异变点数进化。{data.hasSeal && "印记可为一位未进化的虫母开启强化与终极能力，撤回后可再进化。"}</div>
        <div>主基地就绪后开始循环支援，后续周期为基础值。作战援军由 AI 指挥，不占人口。利维坦由你指挥。临时战斗援军最多存活 75 秒，达到上限时等待空位。</div>
      </div>
      {data.evolution!==undefined&&<div className="lv-study-summary">
        <div className="lv-row"><strong>兵种研发</strong><span>军费 {data.wallet}</span><span>异变点 {data.points}</span><span>进化点 {data.evolution}</span></div>
        {data.doctrineCosts && <div className="lv-row">
          <span>中阶　{data.doctrineCosts[0][0]} 军费 + {data.doctrineCosts[0][1]} 异变点</span>
          <span>高阶　{data.doctrineCosts[1][0]} 军费 + {data.doctrineCosts[1][1]} 进化点</span>
        </div>}
        <div className="lv-desc">任命虫母即可获得基础科技。强化后逐项研发中阶。买齐该虫母的中阶并开启终极能力后，可逐项研发高阶。印记不减免费用。进化点与英雄加点、点数商店共用，已研发的项目保留原价。</div>
      </div>}
      {canSetWill && <div className="lv-row lv-wills">
        <strong>瑞罗斯 · 固定意志</strong>
        <Tabs ariaLabel="固定意志" items={wills.map((label, i) => ({ key: String(i), label, disabled: running }))}
          value={String(data.will)} onChange={id => issue("will", id)} />
      </div>}
      <div className="lv-council">
        {data.queens.map(q => {
          const points = pointQueens?.find(offer => offer.id === q.id);
          const onSale = q.onSale || !!points;
          return <Card key={q.id} selected={appointed(q)} className="lv-queen">
            <div className="lv-row lv-queen-head">
              <QueenIcon queen={q} />
              <div className="lv-queen-name">
                <b>{q.name}</b>
                <span style={{ color: rankColor(queenRank(q)) }}>{q.quality || "初始解锁"}</span>
              </div>
              {!q.unlocked ? <Chip tone={onSale ? "gold" : undefined}>{onSale ? "在售 · 未解锁" : "未解锁"}</Chip> :
              <Button size="sm" variant={q.active ? "ghost" : "primary"} disabled={running || (!q.active && !q.standby && full)}
                onClick={() => issue("queen", q.id)} ariaLabel={(q.standby ? "取消候补" : q.active ? "撤下" : "任命") + q.name}>
                {q.standby ? "取消候补" : q.active ? "撤下" : full ? "席位已满" : "任命"}
              </Button>}
            </div>
            <div className="lv-row lv-queen-meta">
              {queenRoles[q.id] && <Chip tone={appointed(q) ? "accent" : undefined}>{queenRoles[q.id]}</Chip>}
              {q.first && <span>首次生效 <strong>{q.first}</strong></span>}
            </div>
            <div className="lv-desc">{highlight(q.desc)}</div>
            <div className="lv-perk" data-live={enhanced(data, q)}><strong>强化</strong>{highlight(q.enhanced)}</div>
            <div className="lv-perk" data-live={appointed(q) && (q.marked || (data.power >= 75 && q.upgraded))}><strong>终极</strong>{highlight(q.ultimate)}</div>
            <Doctrine data={data} q={q} running={running} issue={issue}/>
            {!q.unlocked ? <div className="lv-row lv-queen-purchase">
              {(q.onSale || !points) && <>
                <span>军费 {priceTag(q.price)}</span>
                {q.onSale && onOpenEvolution ?
                  <Button size="sm" variant="gold" disabled={running} onClick={() => onOpenEvolution(q.id)}
                    ariaLabel={q.name + "本层在售，前往进化腔"}>前往进化腔</Button> :
                  <Chip tone={q.onSale ? "gold" : undefined}>{q.onSale ? "进化腔在售" : "本层未上架"}</Chip>}
              </>}
              {points &&
                <Button size="sm" variant="gold" disabled={running} onClick={points.open}
                  ariaLabel={q.name + "本层在售，前往点数商店"}>点数商店 · {points.price} 点</Button>}
            </div> : <div className="lv-row lv-queen-actions">
              {data.hasSeal && <Button size="sm" disabled={running || !q.active || q.upgraded}
                ariaLabel={q.name + (q.marked ? "撤回印记" : "指定印记")}
                title={q.marked ? "撤回后可重新指定或花费异变点数进化" : q.upgraded ? "已进化的虫母无法指定印记" : "印记使一名在任虫母直接获得强化与终极能力"}
                onClick={() => issue("seal", q.id)}>{q.marked ? "撤回印记" : "指定印记"}</Button>}
              {q.marked ? <Chip tone="gold">印记已激活终极能力</Chip> :
                q.upgraded ? <Chip tone={data.power >= 75 ? "gold" : undefined}>{data.power >= 75 ? "已进化" : "已进化 · 需 75 霸权"}</Chip> :
                <Button size="sm" variant="gold" disabled={running || !q.active || data.power < 75 || data.points < 2}
                  ariaLabel={`进化${q.name}，消耗 2 点异变点数`}
                  onClick={() => confirmOrder("进化" + q.name, heading("花费 2 点异变点数", q.ultimate), "进化", () => issue("upgrade", q.id))}>
                  进化 · 2 点
                </Button>}
            </div>}
          </Card>;
        })}
      </div>
    </Stack>
  );
}

function TalentNode({ talent: t, running, issue, data }: { talent: Mutation } & Controls) {
  const learn = t.canLearn && !running;
  const undo = t.canUndo && !running;
  const hint = running ? "战斗中" : t.rank >= t.max ? "已满级" : learn ? "左键学习 · 消耗 1 点"
    : data.points <= 0 ? "异变点数不足"
    : t.tier === 4 && data.talents.filter(n => n.tier === 4 && n.rank).length >= data.ultimateLimit ? "已达终极天赋上限"
    : `需本系前置投入 ${t.requires} 点`;
  return (
    <GameTooltip content={<>{heading(t.name, t.desc)}<div className="lv-desc">{hint}{undo ? " · 右键退点" : ""}</div></>}>
      <button className="lv-talent" type="button" data-learned={t.rank > 0} data-available={learn} aria-label={`${t.name} ${t.rank}/${t.max}`}
        aria-disabled={!learn && !undo} onClick={() => { if (learn) { deck.click("Upgrade"); issue("talent", t.id); } }}
        onContextMenu={e => { e.preventDefault(); if (undo) { deck.click("Upgrade"); issue("undo", t.id); } }}
        onKeyDown={e => {
          if (e.key === "Delete" && undo) { e.preventDefault(); deck.click("Upgrade"); issue("undo", t.id); }
        }}>
        <span className="lv-node-art">
          <AssetImage path={itemArt(iconFor(t.icon))} width="100%" height="100%" fit="contain" />
          <b>{t.rank}/{t.max}</b>
        </span>
        <span>{t.name}</span>
      </button>
    </GameTooltip>
  );
}

function Evolution({ data, running, issue }: Controls) {
  const ultimates = data.talents.filter(t => t.tier === 4 && t.rank > 0).length;
  return (
    <Stack>
      <div className="lv-row lv-tree-head">
        <span>左键学习，右键或 Delete 退回本场战斗前新加的点数。</span>
        <Chip tone="gold">终极天赋 {ultimates} / {data.ultimateLimit}</Chip>
        <Button size="sm" disabled={running || !data.reset || !data.talents.some(t => t.rank > 0)}
          onClick={() => confirmOrder("重置异变天赋", "返还本次投入天赋树的点数。每个大层可免费重置一次。", "确认重置", () => issue("reset", "all"))}>
          {data.reset ? "免费重置" : data.talents.some(t => t.rank) ? "本层已重置" : "尚未加点"}
        </Button>
      </div>
      <div className="lv-tree">
        {branches.map((branch, i) => {
          const nodes = data.talents.filter(t => t.branch === i);
          const spent = nodes.reduce((total, t) => total + t.rank, 0);
          return (
            <Plate key={branch} data-branch={String(i)} className="lv-branch">
              <SectionHeader title={branch} sub={`投入 ${spent} 点`} />
              {[0, 1, 2, 3, 4].map(tier => {
                const row = nodes.filter(t => t.tier === tier);
                if (!row.length) return null;
                return (
                  <div key={tier} className="lv-tier" data-open={spent >= row[0].requires}>
                    <span className="lv-tier-label">{row[0].requires} 点</span>
                    {row.map(t => <TalentNode key={t.id} talent={t} running={running} issue={issue} data={data} />)}
                  </div>
                );
              })}
            </Plate>
          );
        })}
      </div>
    </Stack>
  );
}

function Forms({ data, running, issue }: Controls) {
  const selected = data.forms.find(f => f.active);
  return (
    <Stack>
      <SectionHeader title="最终进化" sub={selected ? selected.name : "本次旅程只能选择一次"} />
      <div className="lv-forms">
        {data.forms.map(form => (
          <Card className="lv-form" selected={form.active} key={form.id}>
            <ItemIcon icon={iconFor(form.icon)} quality={form.active ? 4 : 3} size={72}/>
            <strong>{form.name}</strong>
            <div className="lv-desc">{highlight(form.desc)}</div>
            <div className="lv-requirement">{form.active ? "进化完成" : highlight(form.requirement)}</div>
            <Button block variant="primary" disabled={running || !!selected || !form.available}
              onClick={() => confirmOrder("进化为" + form.name, heading("一经选择，本次旅程无法更改。", form.desc), "确认进化", () => issue("form", form.id))}>
              {form.active ? "已进化" : selected ? "已锁定" : form.available ? "选择形态" : "条件未达成"}
            </Button>
          </Card>
        ))}
      </div>
    </Stack>
  );
}

const surfaces: [string, string][] = [
  ["工业", "planetview_valhalla_diffuse"], ["农业", "planetviewagria_diff"],
  ["军事", "planetview_newfolsomdiffuse"], ["原始", "planetviewzerusgrass_diff"],
  ["火山", "charplanetviewex1_diffuse"], ["冰封", "planetviewkaldr_diffuse"],
  ["萨尔那加", "smx2_starmap_ui_mission_ulnarplanet_top_diff"],
  ["帝国", "smx2_starmap_ui_mission_korhalplanet_diff"], ["虚空", "smx2_starmap_ui_mission_slaynplanet_dif"],
];

function PlanetGlobe({ kind, live }: { kind: string; live?: Display }) {
  const surface = surfaces.find(([keyword]) => kind.includes(keyword))?.[1] ?? "planet_trev";
  return (
    <span className="lv-globe" data-live={!!live}>
      <AssetImage path={`assets/planets/${surface}.png`} width="100%" height="100%" fit="cover" />
      {live && <OrbitPlanet path={`theme/Planets/${surface}.jpg`} animate={live.animate} fps={live.fps} />}
    </span>
  );
}

/** 处置与基因选择是同一条命令，换星球后不可沿用上一个选择。 */
function OrderPlanet({ planet, army, issue, running, display }: { planet: DominionPlanet; army: NonNullable<LeviathanFrame["army"]>; display: Display } & Pick<Controls, "issue" | "running">) {
  const [optionId, setOption] = useState(planet.options.length === 1 ? planet.options[0].id : "");
  const [geneId, setGene] = useState("");
  const selected = planet.options.find(o => o.id === optionId);
  const needsGene = optionId === "eat" && planet.genes.length > 0;
  const gene = needsGene ? planet.genes.find(g => g.id === geneId) : undefined;
  const candidates = planet.squads ?? [];
  const [squadId, setSquad] = useState("");
  const [slot, setSlot] = useState("");
  const infect = optionId === "infect" && candidates.length > 0;
  const full = army.length >= 20;
  const keep = full && slot === "0";
  const squad = candidates.length === 1 ? candidates[0] : candidates.find(s => s.id === squadId);
  const replaced = army.find(s => s.id === slot);
  const hint = !selected ? "选择一种处置方式" : needsGene && !gene ? "从候选基因中选择一种"
    : infect && !keep && !squad ? "选择一支感染小队"
    : infect && full && !keep && !replaced ? "选择替换位置或保留原编制" : "";
  function commit() {
    if (!selected || running || hint) return;
    const arg = infect && squad && !keep ? squad.id + (full ? "-" + slot : "") : gene?.id ?? "0";
    confirmOrder(selected.name + " · " + planet.name,
      <Stack>
        {heading("处置后无法撤回", selected.desc)}
        {gene && <Card>{heading(gene.name, gene.desc)}</Card>}
        {infect && (keep ? <Card>保留原编制</Card> : squad &&
          <Card>{heading((replaced ? "替换第 " + slot + " 队「" + replaced.name + "」为" : "加入") + squad.name, squad.desc)}</Card>)}
      </Stack>, "确认处置", () => issue("planet", `${planet.id}.${selected.id}.${arg}`));
  }
  return (
    <div className="lv-disposition">
      <Plate className="lv-world">
        <Chip tone="accent">{planet.kind}</Chip>
        <PlanetGlobe kind={planet.kind} live={display} />
        <h2>{planet.name}</h2>
      </Plate>
      <Stack>
        <div className="lv-choice-list" role="group" aria-label="星球处置">
          {planet.options.map(o => (
            <button key={o.id} type="button" className="lv-choice" data-order={o.id}
              aria-pressed={o.id === optionId} disabled={running}
              onClick={() => { deck.click("Navigation"); setOption(o.id); }}>
              <b>{o.name}</b><span>{highlight(o.desc)}</span>
            </button>
          ))}
        </div>
        {needsGene && <>
          <SectionHeader title="选择吸收的基因" />
          <Grid min={180}>{planet.genes.map(g => (
            <button type="button" key={g.id} className="lv-choice lv-gene" aria-pressed={g.id === gene?.id}
              disabled={running} onClick={() => { deck.click("Navigation"); setGene(g.id); }}>
              {heading(g.name, g.desc)}
            </button>
          ))}</Grid>
        </>}
        {infect && <>
          <SectionHeader title={candidates.length === 1 ? "本次感染" : "选择一支感染小队"} sub={army.length * 5 + " / 100 人口"} />
          <Grid min={205}>{candidates.map(s => (
            <button key={s.id} type="button" className="lv-choice lv-gene"
              aria-pressed={s.id === squad?.id && !keep} disabled={running}
              onClick={() => { deck.click("Navigation"); setSquad(s.id); if (keep) setSlot(""); }}>
              {heading(s.name, s.desc)}
            </button>
          ))}</Grid>
          {full && <>
            <SectionHeader title="选择要替换的小队" sub="按出场顺序排列" />
            <Grid min={142}>
              <button type="button" className="lv-choice lv-gene" aria-pressed={keep} disabled={running}
                onClick={() => setSlot("0")}>保留原编制</button>
              {army.map(s => <button type="button" className="lv-choice lv-gene" key={s.id}
                aria-pressed={slot === s.id} disabled={running} onClick={() => setSlot(s.id)} title={s.desc}>
                {s.id} · {s.name}
              </button>)}
            </Grid>
          </>}
        </>}
        <div className="lv-actions">
          <span>{hint || "每颗星球只能处置一次"}</span>
          <Button variant={optionId === "destroy" ? "danger" : "primary"}
            disabled={running || !!hint} onClick={commit}>
            {selected?.name ?? "处置星球"}
          </Button>
        </div>
      </Stack>
    </div>
  );
}

function LegionSchedule({ size }: { size: number }) {
  const rank = Math.floor(size / 5);
  const wave = Math.min(size, 2 + rank);
  const cadence = size === 20 ? "满编后每45秒派出6队，首批在第45秒抵达。" :
    size <= 2 ? "每90秒派出全部" + size + "队，首批在第90秒抵达。" :
    size < 2 * wave ? "第90秒派出" + wave + "队，此后每60秒交替派出" + (size - wave) + "队和" + wave + "队。" :
    "第90秒派出" + wave + "队，此后每60秒派出" + wave + "队。";
  return <>
    <div className="lv-desc">{highlight("军团扩编 " + rank + "/4 · 每批最多" + wave + "队（" + wave * 5 + "人口）" +
      (rank < 4 ? " · 编制达到" + (rank + 1) * 25 + "人口后每批上限提高至" + (3 + rank) * 5 + "人口" : ""))}</div>
    <div className="lv-desc">{highlight(cadence + "按编制顺序循环出击，直至战斗结束。每队最多存活90秒，自动进攻，不占用玩家人口。")}</div>
  </>;
}

function Conquests({ data, issue, running, animate, fps }: Controls & Display) {
  const [id, setId] = useState("");
  const planet = data.pending.find(p => p.id === id) ?? data.pending[0];
  return (
    <Stack>
      {planet ? <>
        {data.pending.length > 1 && <Tabs value={planet.id} onChange={setId} ariaLabel="待处置星球"
          items={data.pending.map(p => ({ key: p.id, label: p.name }))} />}
        <OrderPlanet key={planet.id + ":" + data.revision} planet={planet} army={data.army ?? []} issue={issue} running={running} display={{ animate, fps }} />
      </> : <Card>当前没有待处置的星球。战斗胜利后，可在此决定星球的命运。</Card>}
      {!!data.army?.length && <Card>
        <SectionHeader title="感染军团" sub={data.army.length * 5 + " / 100 人口"} />
        <Meter value={data.army.length * 5} max={100} label="感染军团人口" />
        <LegionSchedule size={data.army.length} />
        <div className="lv-desc">{highlight("25人口生命 +10% · 50人口攻速 +10% · 75人口登场前10秒减伤20% · 100人口加速部署")}</div>
        {data.matrix && <Chip tone="accent">感染母体 · 生命与伤害 +15%</Chip>}
        <details><summary>查看出场顺序</summary>
          <Grid min={192}>{data.army.map(s => <div key={s.id}>{heading(s.id + " · " + s.name, s.desc)}</div>)}</Grid>
        </details>
      </Card>}
      <SectionHeader title="征服记录" sub={data.planets.length + " 颗星球"} />
      <Grid min={310}>
        {data.planets.map((p, i) => (
          <Card key={i} className="lv-history">
            <PlanetGlobe kind={p.kind} />
            <div>
              <strong>{p.name}</strong>
              <div className="lv-desc">{p.kind} · {p.choice}</div>
              <div className="lv-desc">{highlight(p.desc)}</div>
            </div>
          </Card>
        ))}
      </Grid>
    </Stack>
  );
}

export function LeviathanConsole(props: Controls & Display) {
  const { data, running } = props;
  const [tab, setTab] = useState(data.pending.length ? "conquest" : "overview");
  const body = useRef<HTMLDivElement>(null);
  const previousCount = useRef(data.pending.length);
  useEffect(() => {
    if (data.pending.length > previousCount.current) select("conquest");
    previousCount.current = data.pending.length;
  }, [data.pending.length]);
  function select(key: string) {
    setTab(key);
    if (body.current) body.current.scrollTop = 0;
  }
  return (
    <>
      <CommanderBanner id="kerrigan" title="利维坦" owner={"凯瑞甘 · 等级 " + data.level}
        right={<div className="lv-row lv-summary" aria-live="polite">
          <div className="lv-power"><div><b>{data.title}</b>霸权 {data.power} / 100</div>
            <Meter value={data.power} max={100} label="霸权" /></div>
          <Stat label="议会" value={data.queens.filter(appointed).length + " / " + data.slots} />
          <Stat label="异变点数" value={data.points} tone="gold" />
        </div>} />
      <div className="lv-nav">
        <Tabs value={tab} onChange={select} ariaLabel="利维坦" items={[
          { key: "overview", label: "虫群总览" },
          { key: "conquest", label: data.pending.length ? `星球征服  (${data.pending.length})` : "星球征服" },
          { key: "council", label: "虫母议会" },
          ...(data.research?.length ? [{ key: "contracts", label: "佣兵研究" }] : []),
          { key: "tree", label: "异变进化" },
          { key: "forms", label: "最终进化" },
        ]} />
        {running && <Chip tone="danger">战斗中 · 仅可查看</Chip>}
      </div>
      <div className="ck-body lv-body" ref={body}>
        <Reveal key={tab}>
          {tab === "overview" && <SwarmOverview data={data} select={select} />}
          {tab === "conquest" && <Conquests {...props} />}
          {tab === "council" && <Council {...props} />}
          {tab === "contracts" && <CompanyResearch {...props} />}
          {tab === "tree" && <Evolution {...props} />}
          {tab === "forms" && <Forms {...props} />}
        </Reveal>
      </div>
    </>
  );
}
