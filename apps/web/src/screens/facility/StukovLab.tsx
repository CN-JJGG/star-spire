import { highlightDescription } from "../../ui/textHighlights";
import { useLayoutEffect, useRef, useState } from "react";
import type { StukovLabFrame } from "../../protocol/frames";
import {
  Button, Card, Chip, CommanderArt, EmptyState, Grid, ItemIcon, Meter, Plate, SectionHeader, Stack, Stat, Tabs, TwoPane,
} from "../../ui/commander";
import { Switch } from "../../ui/monohud";
import { StukovCultivation } from "./StukovCultivation";

interface Props {
  frame: StukovLabFrame;
  running: boolean;
  pending?: boolean;
  onAction: (token: string) => void;
}

type Host = StukovLabFrame["hosts"][number];
type Graft = Host["options"][number];

const isWildHost = (host: Host) => host.id === "camp" || host.id.startsWith("camp_");

function GraftCard({ freeGrafts, option, clear, occupiedBy, running, onAction, onOpenHost, onCultivate }: {
  freeGrafts?: boolean;
  option: Graft;
  clear: string | null;
  occupiedBy: Host[];
  running: boolean;
  onAction: Props["onAction"];
  onOpenHost: (host: Host) => void;
  onCultivate: (sample: string) => void;
}) {
  const token = option.selected ? clear : option.token;
  const action = option.selected ? "卸下" : "装配";
  const showOccupants = !option.selected && option.reason === "缺少可用样本" && occupiedBy.length > 0;
  const status = showOccupants ? "样本已被其他宿主装配" :
    option.reason === "缺少可用样本" ? `缺少${option.sample}供体样本` : option.reason;
  return (
    <Card className="sk-genetics-card" tone="raised" selected={option.selected} hoverSound={null}>
      <div className="ck-card-head">
        <ItemIcon icon={option.icon ?? null} quality={1} />
        <span className="ck-card-title">{option.name}</span>
        {option.selected ? <Chip tone="ok">已装配</Chip> : freeGrafts ? <Chip>自由嫁接</Chip> : <Chip>容量 {option.load / 2}</Chip>}
      </div>
      <div className="sk-genetics-lineage">
        <ItemIcon icon={option.sampleIcon} quality={1} size={27} />
        <span>供体 <strong>{option.sample}</strong></span>
        <span>宿主 <strong>{option.host}</strong></span>
      </div>
      <p className="ck-card-text">{highlightDescription(option.description)}</p>
      <div className="ck-card-foot sk-genetics-card-foot">
        <span className="ck-card-sub">
          {freeGrafts ? "免样本 · 不占容量" : option.selected ? `另有 ${option.free} 份可用` :
            option.token ? `${option.free} 份可用` : status}
        </span>
        {token && (
          <Button variant={option.selected ? "ghost" : "primary"} disabled={running}
            onClick={() => onAction(token)} ariaLabel={`${action}${option.name}`}>
            {action}
          </Button>
        )}
        {!token && option.reason === "缺少可用样本" && (
          <Button variant="default" onClick={() => onCultivate(option.sampleId)}>去培育</Button>
        )}
      </div>
      {showOccupants && (
        <div className="sk-genetics-sample-links">
          {occupiedBy.map((host) => (
            <Button key={host.id} size="sm" variant="ghost" onClick={() => onOpenHost(host)}>
              查看{host.name}
            </Button>
          ))}
        </div>
      )}
    </Card>
  );
}

function Ascension({ hero, running, onAction }: Pick<Props, "running" | "onAction"> & {
  hero: NonNullable<StukovLabFrame["hero"]>;
}) {
  const [selectedLevel, setSelectedLevel] = useState("");
  const ascensions = hero.ascensions ?? [];
  const active = ascensions.find((stage) => String(stage.level) === selectedLevel)
    ?? ascensions.find((stage) => stage.available)
    ?? ascensions.find((stage) => !stage.options.some((option) => option.selected))
    ?? ascensions.at(-1);
  const next = hero.stages[hero.tier]?.level ?? hero.primal?.level;
  return (
    <Stack>
      <Plate tone="raised" className="sk-asc-panel">
        <SectionHeader title="病毒飞升" right={`${hero.level} / ${hero.levelCap} 级`}
          sub={next && next > hero.level ? `距下次解锁 ${next - hero.level} 级` : undefined} />
        <Meter label="斯托科夫等级" value={hero.level} max={hero.levelCap} />
        {/* 等级轨道：四个阶段节点，已达成的点亮，下一个换成金色 */}
        <div className="sk-asc-track">
          {hero.stages.map((stage) => (
            <div key={stage.level} className="sk-asc-node"
              data-reached={hero.level >= stage.level ? "true" : undefined}
              data-next={hero.level < stage.level && stage.level === next ? "true" : undefined}>
              <b>{stage.level} 级</b>
              <span>{stage.name}</span>
            </div>
          ))}
        </div>
      </Plate>
      {active && (
        <Stack className="sk-ascension-options">
          <SectionHeader title="飞升抉择" right={active.available ? "选择后增加 5 点突变容量" :
            active.options.some((option) => option.selected) ? "已选择" : `${active.level} 级解锁`} />
          <Tabs className="sk-lab-filter" ariaLabel="飞升等级" value={String(active.level)} onChange={setSelectedLevel} items={ascensions.map((stage) => ({
            key: String(stage.level),
            label: `${stage.level} 级${stage.available ? " · 待选择" : stage.options.some((option) => option.selected) ? " · 已选" : ""}`,
          }))} />
          <Grid min={280} className="sk-grid-fill">
            {active.options.map((option) => (
              <Card key={option.id} tone="raised" selected={option.selected} className="sk-genetics-card" hoverSound={null}>
                <div className="ck-card-head">
                  <ItemIcon icon={option.icon} quality={1} />
                  <span className="ck-card-title">{option.name}</span>
                </div>
                <p className="ck-card-text">{highlightDescription(option.description)}</p>
                <div className="ck-card-foot sk-genetics-card-foot">
                  {option.selected ? <Chip tone="ok">已选择</Chip> : option.token && (
                    <Button variant="primary" disabled={running} onClick={() => onAction(option.token!)}>
                      选择{option.name}
                    </Button>
                  )}
                </div>
              </Card>
            ))}
          </Grid>
        </Stack>
      )}
      <SectionHeader title="主修毒株" />
      <Grid min={250} className="sk-grid-fill">
        {hero.plagues.map((plague) => (
          <Card key={plague.id} tone="raised" selected={plague.selected} className="sk-genetics-card sk-plague-card" hoverSound={null}>
            <div className="ck-card-head">
              <ItemIcon icon={plague.icon ?? null} quality={1} />
              <span className="ck-card-title">{plague.name}</span>
            </div>
            <p className="ck-card-text">{highlightDescription(plague.description)}</p>
            <div className="ck-card-foot sk-genetics-card-foot">
              {plague.selected ? <Chip tone="ok">当前毒株</Chip> : plague.token && (
                <Button disabled={running} onClick={() => onAction(plague.token!)}>采用毒株</Button>
              )}
            </div>
          </Card>
        ))}
      </Grid>
      {hero.primal && (
        <Card tone="raised" hoverSound={null}>
          <div className="ck-card-head">
            <ItemIcon icon={hero.primal.icon} quality={1} />
            <span className="ck-card-title">{hero.primal.name}</span>
            <Chip tone={hero.primal.unlocked ? "ok" : undefined}>
              {hero.primal.unlocked ? "已解锁" : `${hero.primal.level} 级解锁`}
            </Chip>
          </div>
          <p className="ck-card-text">{highlightDescription(hero.primal.description)}</p>
        </Card>
      )}
    </Stack>
  );
}

export function StukovLab({ frame, running, pending, onAction }: Props) {
  const research = frame.protossResearch;
  const researchProgress = frame.protossResearchProgress;
  const busy = running || Boolean(pending);
  const [view, setView] = useState(frame.freeGrafts ? "grafts" : "cultivation");
  const [selectedSample, setSelectedSample] = useState<string>();
  const [selected, setSelected] = useState("");
  const [hostGroup, setHostGroup] = useState("army");
  const [availableOnly, setAvailableOnly] = useState(false);
  const hostDetails = useRef<HTMLElement>(null);
  const focusHost = useRef(false);
  const heroes = frame.hero;
  const pendingAscensions = heroes?.ascensions?.filter((stage) => stage.available).length ?? 0;
  const groupHosts = frame.hosts.filter((host) => isWildHost(host) === (hostGroup === "wild"));
  const hosts = groupHosts.filter((host) => !availableOnly || host.ready)
    .sort((first, second) => Number(second.ready) - Number(first.ready));
  const host = hosts.find((entry) => entry.id === selected) ?? hosts[0];
  const equipped = host?.options.find((option) => option.selected);
  const hostLoad = host ? host.options.filter((option) => option.selected).reduce((sum, option) => sum + option.load, 0) / 2 : 0;
  const equippedBySample = new Map<string, Host[]>();
  for (const entry of frame.hosts) {
    const equippedOption = entry.options.find((option) => option.selected);
    if (!equippedOption) continue;
    const holders = equippedBySample.get(equippedOption.sampleId) ?? [];
    holders.push(entry);
    equippedBySample.set(equippedOption.sampleId, holders);
  }
  function openHost(entry: Host) {
    focusHost.current = true;
    if (!entry.ready) setAvailableOnly(false);
    setSelected(entry.id);
    setHostGroup(isWildHost(entry) ? "wild" : "army");
    setView("grafts");
  }
  function openCultivation(sample: string) {
    setSelectedSample(sample);
    setView("cultivation");
  }
  useLayoutEffect(() => {
    if (!focusHost.current || view !== "grafts" || !hostDetails.current) return;
    focusHost.current = false;
    hostDetails.current.scrollIntoView({ block: "start" });
    hostDetails.current.focus({ preventScroll: true });
  }, [view, selected, host]);

  return (
    <Stack className="sk-genetics">
      {/* 页头摘要 HUD：斯托科夫立绘当氛围锚点 + 原始样本库存 + 突变容量 */}
      <Plate tone="raised" className="sk-lab-hud">
        <div className="sk-lab-hud-art">
          <CommanderArt id="stukov" height="100%" bust />
        </div>
        <div className="sk-lab-hud-body">
          <SectionHeader
            title="实验室摘要"
            sub="原始样本 · 突变容量"
            right={running ? "本关配置已锁定" : pending ? <span role="status">正在保存…</span> : undefined}
          />
          <div className="sk-lab-hud-stats">
            {frame.rawSamples.map((sample) => (
              <Stat key={sample.id} label={sample.name} value={sample.count} tone="accent" />
            ))}
          </div>
        </div>
        <div className="sk-lab-hud-cap">
          {frame.freeGrafts ? (
            <Stat label="开发者 · 自由嫁接" value="无限制" hint="不解锁宿主 · 独立保存" />
          ) : <>
            <div className="sk-research-track-head">
              <span>突变容量</span>
              <b>{frame.used / 2} / {frame.capacity / 2}</b>
            </div>
            <Meter label="突变容量" value={frame.used / 2} max={frame.capacity / 2} />
            <span className="sk-lab-hud-note">科技 +1 · 飞升 +5</span>
          </>}
        </div>
      </Plate>
      <Tabs className="sk-lab-navigation" ariaLabel="实验室功能" value={view} onChange={(tab) => { setSelectedSample(undefined); setView(tab); }} items={[
        { key: "cultivation", label: "样本培育" },
        { key: "grafts", label: "嫁接配置" },
        { key: "research", label: research ? `星灵研究 (${research.pending})` :
          researchProgress ? `星灵研究 ${researchProgress.current}/${researchProgress.required}` : "星灵研究" },
        { key: "ascension", label: pendingAscensions ? `病毒飞升 (${pendingAscensions})` : "病毒飞升", disabled: !heroes },
      ]} />
      {view === "grafts" && (
        <div className="sk-genetics-work">
          <TwoPane leftStars={2.8} rightStars={7.2}
            left={
              <Plate tone="raised">
                <SectionHeader title="宿主" right={`${groupHosts.filter((entry) => entry.ready).length} / ${groupHosts.length}`} />
                <Tabs className="sk-lab-filter" ariaLabel="宿主类别" value={hostGroup} onChange={setHostGroup} items={[
                  { key: "army", label: "感染部队" }, { key: "wild", label: "野生营地" },
                ]} />
                <div className="sk-genetics-filter">
                  <Switch checked={availableOnly} onCheckedChange={setAvailableOnly} aria-label="只看已有宿主" />
                  <span aria-hidden="true">只看已有宿主</span>
                </div>
                {hosts.length > 0 ? (
                  <div className="sk-genetics-hosts">
                    <Tabs ariaLabel="选择宿主" value={host?.id ?? ""} onChange={setSelected} sound="Navigation"
                      items={hosts.map((entry) => ({
                        key: entry.id,
                        label: <span className="sk-genetics-host-label">
                          <ItemIcon icon={entry.icon ?? null} quality={1} size={30} />
                          <span><strong>{entry.name}</strong>
                            <small>{entry.options.find((option) => option.selected)?.name ?? (entry.ready ? "未装配" : "尚未拥有")}</small>
                          </span>
                        </span>,
                      }))} />
                  </div>
                ) : <EmptyState text="该类别暂无已拥有的宿主。" />}
              </Plate>
            }
            right={host ? (
              <section tabIndex={-1} ref={hostDetails} aria-label={host.name}>
                <Stack>
                  {/* 当前宿主摘要条：选中宿主一眼能看清是谁、装了什么、占多少容量 */}
                  <Plate className="sk-host-summary">
                    <ItemIcon icon={host.icon ?? null} quality={1} size={42} />
                    <div className="sk-host-summary-text">
                      <strong>{host.name}</strong>
                      <span>{equipped ? "已装配 " + equipped.name : "尚未装配嫁接"}</span>
                    </div>
                    <div className="sk-host-summary-chips">
                      {frame.freeGrafts ? <Chip>自由嫁接</Chip> : <Chip tone="accent">容量 {hostLoad} / {frame.capacity / 2}</Chip>}
                      <Chip tone={host.ready ? "ok" : undefined}>{host.ready ? "已拥有" : "尚未拥有"}</Chip>
                    </div>
                  </Plate>
                  <SectionHeader title="嫁接方案" right={`${host.options.length} 种嫁接`} />
                  <Grid min={290} className="sk-grid-fill">
                    {host.options.map((option) => (
                      <GraftCard freeGrafts={frame.freeGrafts} key={option.id} option={option} clear={host.clearToken}
                        occupiedBy={equippedBySample.get(option.sampleId) ?? []}
                        running={busy} onAction={onAction} onOpenHost={openHost} onCultivate={openCultivation} />
                    ))}
                  </Grid>
                </Stack>
              </section>
            ) : <EmptyState text="切换宿主类别或取消筛选以查看嫁接方案。" />}
          />
        </div>
      )}
      {view === "research" && (
        <Stack>
          <SectionHeader title="星灵嫁接研究" right={research ? `${research.pending} 次待选择` : undefined} />
          <span className="sk-lab-note">每赢下一场有星灵敌军的战斗，获得一次研究机会。可累计，按获得顺序逐次选择，直到全部解锁。</span>
          {researchProgress && (
            <Plate tone="raised" className="sk-research-progress">
              <Stat label={research ? "待领取研究" : "下次研究"}
                value={research ? `${research.pending} 次` : `${researchProgress.current} / ${researchProgress.required}`}
                tone={research ? "gold" : "accent"} />
              <div className="sk-research-track">
                <div className="sk-research-track-head">
                  <span>星灵研究进度</span>
                  <b>{researchProgress.current} / {researchProgress.required}</b>
                </div>
                <Meter label="星灵研究进度" value={researchProgress.current} max={researchProgress.required} />
              </div>
            </Plate>
          )}
          {research ? (
            <Grid min={275}>
              {research.options.map((option) => {
                const recipes = frame.hosts.flatMap((entry) => entry.options.filter((recipe) => recipe.sampleId === option.id));
                return (
                  <Card key={option.id} tone="raised" className="sk-genetics-card" hoverSound={null}>
                    <div className="ck-card-head">
                      <ItemIcon icon={option.icon} quality={1} />
                      <span className="ck-card-title">{option.name}</span>
                      <Chip tone="accent">{option.hosts.length} 个宿主</Chip>
                    </div>
                    <details className="sk-genetics-research">
                      <summary>查看 {recipes.length} 项嫁接效果</summary>
                      <ul>{recipes.map((recipe) => (
                        <li key={recipe.id}><strong>{recipe.host} · {recipe.name}</strong><p>{highlightDescription(recipe.description)}</p></li>
                      ))}</ul>
                    </details>
                    <div className="ck-card-foot sk-genetics-card-foot">
                      <Button variant="primary" disabled={busy} onClick={() => onAction(option.token)}>解锁嫁接</Button>
                    </div>
                  </Card>
                );
              })}
            </Grid>
          ) : <EmptyState text={researchProgress === null ? "全部星灵嫁接研究已解锁。" : "当前没有待选择的星灵研究。"} />}
        </Stack>
      )}
      {view === "cultivation" && (
        <StukovCultivation key={selectedSample ?? "all"} frame={frame} selected={selectedSample}
          running={busy} onAction={onAction} onResearch={() => setView("research")}
          onOpenHost={(id) => {
            const entry = frame.hosts.find((candidate) => candidate.id === id);
            if (entry) openHost(entry);
          }} />
      )}
      {view === "ascension" && heroes && <Ascension hero={heroes} running={busy} onAction={onAction} />}
    </Stack>
  );
}
