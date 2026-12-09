import type { CSSProperties, ReactElement } from "react";
import type { TraitRow } from "../../protocol/frames";
import { AssetImage } from "../../ui/AssetImage";
import { Button, Chip, CommanderArt, Meter, OfferGrid, Plate, Reveal, Stat, Stepper, signed } from "../../ui/commander";
import "./kerrigan.css";
import type { KerriganProps } from "./types";

/**
 * 设计意图 —— 第一印象是刀锋女王站在进化腔里，身旁一条串起六节属性的进化链；
 * 视觉重心是等级环 + 链节；信息三层：链节（点数珠 / 当前加成 / 下一点）→ 顶部可用点 → 右侧进化序列货架。
 */

const PIPS = 10;

/** 点数珠：已投入的是实心，够点数时再挂一颗空心的「下一点」。 */
function Pips({ points, canAdd }: { points: number; canAdd: boolean }): ReactElement {
  const shown = Math.min(points, PIPS);
  return (
    <span className="kr-pips" aria-label={points + " 点"}>
      {Array.from({ length: shown }, (_, i) => (
        <i key={i} className="kr-pip" data-on="true" />
      ))}
      {canAdd ? <i className="kr-pip" /> : null}
      {points > shown ? <span className="kr-step">{"+" + (points - shown)}</span> : null}
    </span>
  );
}

/** Facility.cs:502-535 —— 一节属性：节点 + 名称 / 点数珠 + 当前加成 / 每点步长 / 下一点 + 点数条 + 减一、加一。 */
function ChainNode({
  trait,
  maxPoints,
  running,
  onAllocate,
}: {
  trait: TraitRow;
  maxPoints: number;
  running: boolean;
  onAllocate: (key: string, step: number) => void;
}): ReactElement {
  const on = trait.points > 0;
  return (
    <li className="kr-node" data-on={on ? "true" : undefined}>
      <span className="kr-dot" />
      <div className="kr-node-name">
        <span className="kr-name">{trait.name}</span>
        <Pips points={trait.points} canAdd={!running && trait.add} />
      </div>
      <div className="kr-node-num">
        <span className="kr-delta">{signed(trait.delta, "0")}</span>
        <span className="kr-step">
          {"每点 " + signed(trait.step, "+0") + (trait.add ? "　下一点 " + signed(trait.delta + trait.step, "0") : "")}
        </span>
      </div>
      <div className="kr-node-bar">
        <Meter value={trait.points} max={maxPoints} label={trait.name + " 已投入点数"} />
        <span className="kr-step">{trait.points + " 点"}</span>
      </div>
      <div className="kr-node-ctl">
        <Stepper
          sound="Upgrade"
          decreaseDisabled={running || !on}
          increaseDisabled={running || !trait.add}
          decreaseLabel={trait.name + " 减一点"}
          increaseLabel={trait.name + " 加一点"}
          onDecrease={() => onAllocate(trait.key, -1)}
          onIncrease={() => onAllocate(trait.key, 1)}
        />
      </div>
    </li>
  );
}

/** Facility.cs:218-222 —— 凯瑞甘：左进化腔（等级环 + 立绘 + 进化链）/ 右进化序列 */
export function KerriganFacility({ frame, running, send }: KerriganProps) {
  const allocate = (key: string, step: number) => send({ action: "allocate", key, step });
  const buy = (token: string) => send({ action: "facility_buy", token });
  const spent = frame.traits.reduce((sum, trait) => sum + trait.points, 0);
  const maxPoints = frame.traits.reduce((most, trait) => Math.max(most, trait.points), 1);
  const buyable = frame.offers.filter((row) => row.eligible).length;
  return (
    <div className="kr-stage">
      <Reveal index={0}>
        <Plate tone="raised" className="kr-evo">
          <div className="kr-evo-head">
            <AssetImage path="assets/commanders/race_zerg.png" width={44} height={47} fit="contain" className="kr-emblem" />
            <div>
              <div className="kr-evo-title">{"凯瑞甘 · 等级 " + frame.level + " / " + frame.levelCap}</div>
              <div className="kr-evo-sub">进化链 · 每一节按自己的步长吃点数</div>
            </div>
            <div className="kr-evo-stats">
              <Stat
                label="可分配点数"
                value={frame.remaining}
                tone={frame.remaining > 0 ? "gold" : undefined}
                hint={frame.remaining > 0 ? "还有点数没花" : "点数已花完"}
              />
              <Stat label="已投入点数" value={spent} hint={"共 " + frame.traits.length + " 节"} />
            </div>
            <Button disabled={running} onClick={() => allocate("reset", 0)}>
              重置加点
            </Button>
          </div>
          <div className="kr-evo-body">
            <div className="kr-side">
              <AssetImage path="theme/Blizzard/sc2_ui_coop_detail_background_kerrigan.png" fit="cover" className="kr-side-art" />
              <div
                className="kr-gauge"
                role="img"
                aria-label={"等级 " + frame.level + " / " + frame.levelCap}
                style={{ "--kr-level": frame.levelCap > 0 ? (frame.level / frame.levelCap) * 100 : 0 } as CSSProperties}
              >
                <div className="kr-gauge-core">
                  <span className="kr-gauge-num">{frame.level}</span>
                  <span className="kr-gauge-cap">{"/ " + frame.levelCap}</span>
                </div>
              </div>
              <CommanderArt id="kerrigan" height="auto" bust />
            </div>
            <ul className="kr-chain">
              <i className="kr-rail" aria-hidden />
              {frame.traits.map((trait) => (
                <ChainNode
                  key={trait.key}
                  trait={trait}
                  maxPoints={maxPoints}
                  running={running}
                  onAllocate={allocate}
                />
              ))}
            </ul>
          </div>
        </Plate>
      </Reveal>
      <Reveal index={1}>
        <div className="kr-shelf">
          <div className="kr-shelf-head">
            <span className="kr-shelf-title">进化序列</span>
            <span className="kr-shelf-sub">每场战斗胜利后更新</span>
            <span className="kr-shelf-chip">
              <Chip tone="accent">{buyable + " / " + frame.offers.length + " 可购"}</Chip>
            </span>
          </div>
          <OfferGrid rows={frame.offers} min={240} running={running} onBuy={buy} />
        </div>
      </Reveal>
    </div>
  );
}
