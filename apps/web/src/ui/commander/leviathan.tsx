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

function Council({ data, running, issue, onOpenEvolution, pointQueens }: Controls) {
  const count = data.queens.filter(appointed).length;
  const unlocked = data.queens.filter(q => q.unlocked).length;
  const full = count >= data.slots;
  const canSetWill = data.queens.some(q => q.id === "5" && appointed(q) && (q.marked || (q.upgraded && data.power >= 75)));
  return (
    <Stack>
      <SectionHeader title="虫母议会" sub={`已任命 ${count} / ${data.slots}　已解锁 ${unlocked} / ${data.queens.length}`} />
      <div className="lv-desc lv-council-guide">
        <div>扎加拉初始解锁。其他虫母可在<strong>进化序列</strong>用军费招募，或在<strong>点数商店</strong>用属性点招募。{full && count < unlocked ? "席位已满，先撤下一位虫母即可换人。" : "战斗外可自由任免。"}</div>
        <div>霸权达到 50 或掌握万虫之母时，在任虫母获得强化。达到 75 可花费 2 点异变点数进化。{data.hasSeal && "印记可为一位未进化的虫母开启强化与终极能力，撤回后可再进化。"}</div>
        <div>主基地就绪后开始循环支援，后续周期为基础值。作战援军由 AI 指挥，不占人口。利维坦由你指挥。临时战斗援军最多存活 75 秒，达到上限时等待空位。</div>
      </div>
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
              <Button size="sm" variant={q.active ? "ghost" : "primary"} disabled={running || (!q.active && full)}
                onClick={() => issue("queen", q.id)} ariaLabel={(q.active ? "撤下" : "任命") + q.name}>
                {q.active ? "撤下" : full ? "席位已满" : "任命"}
              </Button>}
            </div>
            <div className="lv-row lv-queen-meta">
              {queenRoles[q.id] && <Chip tone={appointed(q) ? "accent" : undefined}>{queenRoles[q.id]}</Chip>}
              {q.first && <span>首次生效 <strong>{q.first}</strong></span>}
            </div>
            <div className="lv-desc">{highlight(q.desc)}</div>
            <div className="lv-perk" data-live={enhanced(data, q)}><strong>强化</strong>{highlight(q.enhanced)}</div>
            <div className="lv-perk" data-live={appointed(q) && (q.marked || (data.power >= 75 && q.upgraded))}><strong>终极</strong>{highlight(q.ultimate)}</div>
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
function OrderPlanet({ planet, issue, running, display }: { planet: DominionPlanet; display: Display } & Pick<Controls, "issue" | "running">) {
  const [optionId, setOption] = useState(planet.options.length === 1 ? planet.options[0].id : "");
  const [geneId, setGene] = useState("");
  const selected = planet.options.find(o => o.id === optionId);
  const needsGene = optionId === "eat" && planet.genes.length > 0;
  const gene = needsGene ? planet.genes.find(g => g.id === geneId) : undefined;
  function commit() {
    if (!selected || running || (needsGene && !gene)) return;
    confirmOrder(selected.name + " · " + planet.name,
      <Stack>
        {heading("处置后无法撤回", selected.desc)}
        {gene && <Card>{heading(gene.name, gene.desc)}</Card>}
      </Stack>, "确认处置", () => issue("planet", `${planet.id}.${selected.id}.${gene?.id ?? "0"}`));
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
        <div className="lv-actions">
          <span>{!selected ? "选择一种处置方式" : needsGene && !gene ? "从候选基因中选择一种" : "每颗星球只能处置一次"}</span>
          <Button variant={optionId === "destroy" ? "danger" : "primary"}
            disabled={running || !selected || (needsGene && !gene)} onClick={commit}>
            {selected?.name ?? "处置星球"}
          </Button>
        </div>
      </Stack>
    </div>
  );
}

function Conquests({ data, issue, running, animate, fps }: Controls & Display) {
  const [id, setId] = useState("");
  const planet = data.pending.find(p => p.id === id) ?? data.pending[0];
  return (
    <Stack>
      {planet ? <>
        {data.pending.length > 1 && <Tabs value={planet.id} onChange={setId} ariaLabel="待处置星球"
          items={data.pending.map(p => ({ key: p.id, label: p.name }))} />}
        <OrderPlanet key={planet.id} planet={planet} issue={issue} running={running} display={{ animate, fps }} />
      </> : <Card>当前没有待处置的星球。战斗胜利后，可在此决定星球的命运。</Card>}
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
          {tab === "tree" && <Evolution {...props} />}
          {tab === "forms" && <Forms {...props} />}
        </Reveal>
      </div>
    </>
  );
}
