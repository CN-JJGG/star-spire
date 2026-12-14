import { useLayoutEffect, useRef, useState } from "react";
import type { StukovLabFrame } from "../../protocol/frames";
import { Button, Card, Chip, EmptyState, Grid, ItemIcon, SectionHeader, Stack, Tabs } from "../../ui/commander";
import { highlightDescription } from "../../ui/textHighlights";

const RACE_TABS = [
  { key: "all", label: "全部" },
  { key: "terran", label: "人类" },
  { key: "zerg", label: "异虫" },
  { key: "protoss", label: "星灵" },
];

export function StukovCultivation({ frame, selected, running, onAction, onOpenHost, onResearch }: {
  frame: StukovLabFrame;
  selected?: string;
  running: boolean;
  onAction: (token: string) => void;
  onOpenHost: (id: string) => void;
  onResearch: () => void;
}) {
  const [race, setRace] = useState(() => frame.samples.find((sample) => sample.id === selected)?.race ?? "all");
  const selectedCard = useRef<HTMLDivElement>(null);
  const samples = frame.samples.filter((sample) => race === "all" || sample.race === race)
    .sort((first, second) => Number(second.unlocked) - Number(first.unlocked));
  const canCultivate = samples.filter((sample) => sample.token).length;
  const equipped = new Map(frame.hosts.map((host) => [host.id, host.options.find((option) => option.selected)?.sampleId]));

  useLayoutEffect(() => {
    selectedCard.current?.scrollIntoView({ block: "nearest" });
    selectedCard.current?.focus({ preventScroll: true });
  }, [selected]);

  return (
    <Stack>
      <SectionHeader title="样本培育" right={`${canCultivate} 种可培育`} />
      {/* 一整段规则说明改成一条侧边小字：不占标题胶囊，也不把分页栏挤走 */}
      <span className="sk-lab-note">
        {frame.freeGrafts
          ? "自由嫁接可直接装配。此处仍为普通库存，培育会消耗原始样本。"
          : "每个敌对种族提供的原始样本，普通战斗 2 份、高危战斗 3 份、首领战斗 4 份。「样本补助」生效时每个种族再加 1 份。"}
      </span>
      <Tabs className="sk-lab-filter" ariaLabel="供体种族" value={race} onChange={setRace} items={RACE_TABS} />
      {samples.length === 0 && <EmptyState text="没有匹配该种族的供体。" />}
      <Grid min={278} className="sk-grid-fill">
        {samples.map((sample) => (
          <div key={sample.id} ref={selected === sample.id ? selectedCard : undefined} tabIndex={-1}>
            <Card tone="raised" className="sk-genetics-card sk-sample-card" data-race-name={sample.race}
              selected={selected === sample.id} hoverSound={null}>
              <div className="ck-card-head">
                <ItemIcon icon={sample.icon} quality={1} />
                <strong className="ck-card-title">{sample.name}</strong>
                <Chip tone={sample.unlocked ? "ok" : undefined}>{sample.unlocked ? "已解锁" : "待解锁"}</Chip>
              </div>
              <span className="sk-sample-race">{sample.raceName}</span>
              <div className="sk-genetics-sample-facts">
                <span>消耗 <b className="ss-description-resource">{sample.cost}</b> 份{sample.raceName}原始样本</span>
                <span data-tone="stock">库存 <b className="ss-description-value">{sample.owned - sample.equipped} / {sample.owned}</b> 可用</span>
              </div>
              <details className="sk-genetics-research">
                <summary>适用宿主与装配位置（{sample.hosts.length}）</summary>
                <div className="sk-genetics-sample-links">
                  {sample.hosts.map((host) => (
                    <Button key={host.id} size="sm" variant="ghost" onClick={() => onOpenHost(host.id)}>
                      {host.name}{equipped.get(host.id) === sample.id ? " · 已装配" : ""}
                    </Button>
                  ))}
                </div>
              </details>
              <div className="ck-card-foot sk-genetics-card-foot">
                <span className="ck-card-sub">{highlightDescription(sample.reason)}</span>
                {!sample.unlocked && sample.race === "protoss" && frame.protossResearch && (
                  <Button variant="ghost" onClick={onResearch}>查看星灵研究</Button>
                )}
                <Button className="sk-cultivate-action" variant="primary" disabled={running || !sample.token} ariaLabel={`培育${sample.name}样本`}
                  onClick={() => { if (sample.token) onAction(sample.token); }}>
                  培育
                </Button>
              </div>
            </Card>
          </div>
        ))}
      </Grid>
    </Stack>
  );
}
