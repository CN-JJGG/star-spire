/**
 * 斯托科夫进化腔 · 指挥官档案栏 + 属性加点板。
 *
 * 版面照「生化实验室档案」来排：左侧竖向档案（立绘 + 等级 / 可用点数 / 感染点数），
 * 右侧属性加点板（每项一条：名称 + 已分配点数刻度 + 当前收益 + 加减）。
 * 只用 ui/commander 的控件与 --ck-* / --sk-* 令牌；动作名、按钮文案与可访问性标签保持原样：
 *   allocate key=<属性> step=±1 / key=reset step=0，重置钮文案「重置加点」。
 */
import type { CSSProperties } from "react";
import type { TraitRow } from "../../protocol/frames";
import { Button, Card, CommanderArt, Grid, Meter, Plate, SectionHeader, Stat, Stepper, signed } from "../../ui/commander";

/** 刻度格数：已分配点数按格子点亮（超过就画满，具体数字仍由标题右侧给出）。 */
const PIPS = 8;

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

export interface StukovProfileProps {
  level: number;
  levelCap: number;
  remaining: number;
  used: number;
  capacity: number;
  running: boolean;
  onReset: () => void;
}

/** 左侧竖向档案：立绘 + 摘要指标 + 重置加点。 */
export function StukovProfile({ level, levelCap, remaining, used, capacity, running, onReset }: StukovProfileProps) {
  return (
    <Plate tone="raised" className="sk-profile">
      <div className="sk-profile-art">
        <CommanderArt id="stukov" height="100%" bust />
      </div>
      <div className="sk-profile-body">
        <div className="sk-profile-name">
          <strong>斯托科夫</strong>
          <span className="sk-profile-rank">被感染的元帅 · 生化实验室</span>
        </div>
        <div className="sk-profile-metrics">
          <Stat label="可用属性点" value={remaining} tone={remaining > 0 ? "gold" : undefined} />
          <Stat label="感染点数" value={used + " / " + capacity} tone="accent" />
        </div>
        <div className="sk-profile-level">
          <div className="sk-profile-level-head">
            <span>等级进度</span>
            <b>{level + " / " + levelCap}</b>
          </div>
          <Meter value={level} max={levelCap} label="等级进度" />
        </div>
        <Button block disabled={running} onClick={onReset}>
          重置加点
        </Button>
      </div>
    </Plate>
  );
}

/** 一项属性的加点卡：名称 + 已分配点数刻度 + 当前收益 + 加减一对。 */
export function TraitCard({
  trait,
  running,
  onAllocate,
}: {
  trait: TraitRow;
  running?: boolean;
  onAllocate: (key: string, step: number) => void;
}) {
  const lit = Math.min(PIPS, Math.max(0, trait.points));
  return (
    <Card tone="raised" className="sk-trait" interactive data-allocated={trait.points > 0 ? "true" : undefined}>
      <div className="ck-card-head">
        <span className="ck-card-title">{trait.name}</span>
        <span className="sk-trait-points" data-on={trait.points > 0 ? "true" : undefined} style={vars({ "--ck-rank": trait.points > 0 ? "var(--ck-gold)" : "var(--ck-fg-mute)" })}>
          {trait.points + " 点"}
        </span>
      </div>
      <div className="sk-trait-value">
        <b>{signed(trait.delta, "0")}</b>
        <span>每点 {signed(trait.step, "+0")}</span>
      </div>
      <div className="sk-trait-pips" aria-hidden>
        {Array.from({ length: PIPS }, (_, i) => (
          <i key={i} data-on={i < lit ? "true" : undefined} />
        ))}
      </div>
      <div className="ck-card-foot">
        <Stepper
          sound="Upgrade"
          decreaseDisabled={running || !(trait.points > 0)}
          increaseDisabled={running || !trait.add}
          decreaseLabel={trait.name + " 减一点"}
          increaseLabel={trait.name + " 加一点"}
          onDecrease={() => onAllocate(trait.key, -1)}
          onIncrease={() => onAllocate(trait.key, 1)}
        />
      </div>
    </Card>
  );
}

/** 右侧属性加点板：栏目标题 + 自适应属性卡栅格。 */
export function TraitBoard({
  hero,
  level,
  levelCap,
  remaining,
  traits,
  running,
  onAllocate,
}: {
  hero: string;
  level: number;
  levelCap: number;
  remaining: number;
  traits: TraitRow[];
  running?: boolean;
  onAllocate: (key: string, step: number) => void;
}) {
  return (
    <div className="sk-traitboard">
      <SectionHeader title={hero + " · 等级 " + level + " / " + levelCap} sub={"可用属性点 " + remaining} />
      <Grid min={330} className="sk-traits">
        {traits.map((trait) => (
          <TraitCard key={trait.key} trait={trait} running={running} onAllocate={onAllocate} />
        ))}
      </Grid>
    </div>
  );
}
