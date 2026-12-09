import { useState, type CSSProperties, type ReactElement } from "react";
import type { ArtanisFacilityFrame } from "../../protocol/frames";
import { AssetImage } from "../../ui/AssetImage";
import { Chip, Hero, OfferGrid, Plate, Reveal } from "../../ui/commander";
import "./artanis.css";
import type { ArtanisProps } from "./types";

/**
 * 设计意图 —— 议席厅正中是一张星图：四席各一簇水晶星座，席位由内向外点亮，中心晶体写着议席合计；
 * 四块阵营铭牌在下；信息三层：星图（席位分布）→ 铭牌（席位数 / 加成）→ 侧栏档案（科技研发所货架）。
 * 星灵语言：铭牌四角切出朝外的尖角、表面光滑带一道高光、每席一条弧形进度。
 */

/** Facility.cs:544 —— 四议席的加成说明（顺序即 factions 顺序） */
const EFFECTS = ["部队生命", "攻击速度", "护甲与护盾护甲", "部队伤害"];
/** Facility.cs:542 —— 蓝 / 绿 / 金 / 红四席色，落在 --ck-* 令牌上（屏里不写颜色字面量） */
const SEAT_VARS = ["var(--ck-accent)", "var(--ck-ok)", "var(--ck-gold)", "var(--ck-danger)"];

type FactionRow = ArtanisFacilityFrame["factions"][number];
/* ───── 星图几何 ───── */
const CX = 500;
const CY = 236;
const HEX = 20;
/** 四簇星座的位置（左上、右上、左下、右下）与名牌放在簇的上方 / 下方 */
const CLUSTERS = [
  { x: 205, y: 118 },
  { x: 795, y: 118 },
  { x: 205, y: 356 },
  { x: 795, y: 356 },
];
/** 六边形蜂窝的轴坐标：中心 → 第一圈 6 席 → 第二圈 12 席（点亮顺序就是由内向外） */
const RING_1 = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];
const RING_2 = [[2, 0], [1, 1], [0, 2], [-1, 2], [-2, 2], [-2, 1], [-2, 0], [-1, -1], [0, -2], [1, -2], [2, -2], [2, -1]];
const CELLS = [[0, 0], ...RING_1, ...RING_2].map(([q, r]) => ({
  x: HEX * Math.sqrt(3) * (q + r / 2),
  y: HEX * 1.5 * r,
}));
const hexPoints = (x: number, y: number, radius: number): string =>
  [-90, -30, 30, 90, 150, 210]
    .map((deg) => {
      const a = (deg * Math.PI) / 180;
      return (x + radius * Math.cos(a)).toFixed(1) + "," + (y + radius * Math.sin(a)).toFixed(1);
    })
    .join(" ");

/** 背景星点：黄金角撒点，位置固定（不随渲染变化） */
const STARS = Array.from({ length: 44 }, (_, i) => {
  const a = (i * 137.508 * Math.PI) / 180;
  const radius = 110 + ((i * 53) % 360);
  return {
    x: CX + Math.cos(a) * radius * 1.3,
    y: CY + Math.sin(a) * radius * 0.6,
    r: 0.8 + ((i * 7) % 5) * 0.26,
    delay: (i % 7) * 0.6,
  };
});

interface StageProps {
  frame: ArtanisFacilityFrame;
  hover: number | null;
  onHover: (next: number | null) => void;
}

/** 核心水晶：议席合计写在晶体里，两道轨道环绕。 */
function Core({ total }: { total: number }): ReactElement {
  return (
    <g>
      <circle cx={CX} cy={CY} r={170} fill="url(#an-core-glow)" />
      <circle className="an-core-orbit" cx={CX} cy={CY} r={108} />
      <circle className="an-core-orbit" cx={CX} cy={CY} r={150} style={{ animationDuration: "96s", animationDirection: "reverse" }} />
      <polygon
        className="an-crystal"
        fill="url(#an-crystal-fill)"
        points={`${CX},${CY - 80} ${CX + 58},${CY - 40} ${CX + 58},${CY + 40} ${CX},${CY + 80} ${CX - 58},${CY + 40} ${CX - 58},${CY - 40}`}
      />
      <polygon
        className="an-facet"
        points={`${CX},${CY - 80} ${CX + 58},${CY - 40} ${CX},${CY - 14} ${CX - 58},${CY - 40}`}
      />
      <path
        className="an-facet"
        d={`M ${CX - 58} ${CY - 40} L ${CX} ${CY - 14} L ${CX + 58} ${CY - 40} M ${CX - 58} ${CY + 40} L ${CX} ${CY + 56} L ${CX + 58} ${CY + 40} M ${CX} ${CY - 14} L ${CX} ${CY + 56}`}
      />
      <text x={CX} y={CY + 16} textAnchor="middle" className="an-core-total">
        {total}
      </text>
      <text x={CX} y={CY + 120} textAnchor="middle" className="an-core-label">
        议席合计
      </text>
    </g>
  );
}

/** 一席的星座：席位由内向外逐个点亮，点亮的席位之间连成星线，外圈一道虚线环。 */
function Cluster({ faction, index, hover, onHover }: { faction: FactionRow; index: number } & Omit<StageProps, "frame">): ReactElement {
  const at = CLUSTERS[index];
  const capacity = faction.count > 7 ? 19 : 7;
  const cells = CELLS.slice(0, capacity);
  const lit = Math.min(faction.count, capacity);
  const dir = Math.hypot(at.x - CX, at.y - CY);
  const ux = (at.x - CX) / dir;
  const uy = (at.y - CY) / dir;
  const litPoints = cells.slice(0, lit).map((cell) => (at.x + cell.x).toFixed(1) + "," + (at.y + cell.y).toFixed(1));
  const side = at.x < CX ? -1 : 1;
  return (
    <g
      className="an-cluster"
      data-dim={hover !== null && hover !== index ? "true" : undefined}
      data-on={hover === index ? "true" : undefined}
      style={{ color: SEAT_VARS[index] }}
      onMouseEnter={() => onHover(index)}
      onMouseLeave={() => onHover(null)}
    >
      <circle className="an-glow" cx={at.x} cy={at.y} r={66} />
      <line className="an-tether" x1={CX + ux * 158} y1={CY + uy * 158} x2={at.x - ux * 92} y2={at.y - uy * 92} />
      <circle className="an-ring" cx={at.x} cy={at.y} r={86} />
      {lit > 1 ? <polyline className="an-link" points={litPoints.join(" ")} /> : null}
      {cells.map((cell, i) => {
        const x = at.x + cell.x;
        const y = at.y + cell.y;
        return i < lit ? (
          <g key={i}>
            <polygon className="an-halo" points={hexPoints(x, y, HEX)} style={{ animationDelay: i * 0.14 + 0.5 + "s" }} />
            <polygon className="an-seat" points={hexPoints(x, y, HEX - 3)} style={{ animationDelay: i * 0.11 + "s" }} />
            <polygon className="an-facet" points={hexPoints(x, y, HEX - 9)} />
          </g>
        ) : (
          <polygon key={i} className="an-seat-off" points={hexPoints(x, y, HEX - 3)} />
        );
      })}
      <text x={at.x + side * 100} y={at.y - 4} textAnchor={side > 0 ? "start" : "end"} className="an-tag">
        {faction.name}
      </text>
      <text x={at.x + side * 100} y={at.y + 16} textAnchor={side > 0 ? "start" : "end"} className="an-tag-count">
        {faction.count + " 席"}
      </text>
      {faction.count > capacity ? (
        <text x={at.x + 96} y={at.y + 5} textAnchor="start" className="an-more">
          {"+" + (faction.count - capacity)}
        </text>
      ) : null}
    </g>
  );
}

/** 阵营铭牌：席位色 + 席位数 + 弧形进度 + 这一席的加成；与投影 / 星座联动高亮。 */
function Plaque({
  faction,
  index,
  maxCount,
  hover,
  onHover,
}: { faction: FactionRow; index: number; maxCount: number } & Omit<StageProps, "frame">): ReactElement {
  return (
    <div
      className="an-plaque"
      data-dim={hover !== null && hover !== index ? "true" : undefined}
      data-on={hover === index ? "true" : undefined}
      style={{ "--an-color": SEAT_VARS[index] } as CSSProperties}
      onMouseEnter={() => onHover(index)}
      onMouseLeave={() => onHover(null)}
    >
      <div className="an-plaque-top">
        <span className="an-plaque-name">{faction.name}</span>
        <span className="an-plaque-count">{faction.count}</span>
      </div>
      <span className="an-plaque-arc" aria-hidden>
        <i style={{ width: Math.round((faction.count / maxCount) * 100) + "%" }} />
      </span>
      <div className="an-plaque-effect">
        {EFFECTS[index] + " "}
        <b>{"+" + faction.bonus + (index === 2 ? "" : "%")}</b>
      </div>
    </div>
  );
}

function Plaques({ frame, hover, onHover }: StageProps): ReactElement {
  const maxCount = Math.max(1, ...frame.factions.map((faction) => faction.count));
  return (
    <div className="an-plaques">
      {frame.factions.map((faction, index) => (
        <Plaque key={faction.key} faction={faction} index={index} maxCount={maxCount} hover={hover} onHover={onHover} />
      ))}
    </div>
  );
}

/** 星图：四席各一簇水晶星座，席位由内向外点亮。 */
function ChartStage({ frame, hover, onHover }: StageProps): ReactElement {
  const factions = frame.factions;
  const total = factions.reduce((sum, faction) => sum + faction.count, 0);
  return (
    <>
      <svg className="an-holo" viewBox="0 0 1000 470" role="img" aria-label="达拉姆议席：四席的水晶星座与点亮席位">
        <defs>
          <radialGradient id="an-core-glow">
            <stop offset="0" style={{ stopColor: "var(--ck-accent)", stopOpacity: 0.5 }} />
            <stop offset="1" style={{ stopColor: "var(--ck-accent)", stopOpacity: 0 }} />
          </radialGradient>
          <linearGradient id="an-crystal-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: "var(--ck-accent)", stopOpacity: 0.95 }} />
            <stop offset="1" style={{ stopColor: "var(--ck-accent)", stopOpacity: 0.26 }} />
          </linearGradient>
        </defs>
        {STARS.map((star, i) => (
          <circle key={i} className="an-star" cx={star.x.toFixed(1)} cy={star.y.toFixed(1)} r={star.r} style={{ animationDelay: star.delay + "s" }} />
        ))}
        <Core total={total} />
        {factions.map((faction, index) => (
          <Cluster key={faction.key} faction={faction} index={index} hover={hover} onHover={onHover} />
        ))}
      </svg>
      <Plaques frame={frame} hover={hover} onHover={onHover} />
    </>
  );
}

/** 达拉姆议席厅：星图 + 四块阵营铭牌 */
function Chamber({ frame, hover, onHover }: StageProps): ReactElement {
  const total = frame.factions.reduce((sum, faction) => sum + faction.count, 0);
  return (
    <Hero minHeight={420}>
      <div className="an-chamber">
        <div className="an-chamber-head">
          <AssetImage path="assets/commanders/race_protoss.png" width={40} height={43} fit="contain" className="an-emblem" />
          <span className="an-chamber-title">达拉姆议席</span>
          <span className="an-chamber-sub">亚顿之矛战略共识</span>
          <span className="an-chamber-chip">
            <Chip tone="accent">{"议席合计 " + total}</Chip>
          </span>
        </div>
        <ChartStage frame={frame} hover={hover} onHover={onHover} />
      </div>
    </Hero>
  );
}

/** Facility.cs:223-227 —— 阿塔尼斯：议席厅是舞台中心，科技研发所退成侧栏档案 */
export function ArtanisFacility({ frame, running, send }: ArtanisProps) {
  const [hover, setHover] = useState<number | null>(null);
  const buy = (token: string) => send({ action: "facility_buy", token });
  const buyable = frame.offers.filter((row) => row.eligible).length;
  return (
    <div className="an-stage">
      <Reveal index={0}>
        <Chamber frame={frame} hover={hover} onHover={setHover} />
      </Reveal>
      <Reveal index={1}>
        <Plate tone="raised" className="an-archive">
          <div className="an-archive-head">
            <div>
              <div className="an-archive-title">亚顿之矛科技研发所</div>
              <div className="an-archive-sub">每场战斗胜利后更新</div>
            </div>
            <span className="an-archive-chip">
              <Chip tone="accent">{buyable + " / " + frame.offers.length + " 可购"}</Chip>
            </span>
          </div>
          <OfferGrid rows={frame.offers} min={300} running={running} onBuy={buy} />
        </Plate>
      </Reveal>
    </div>
  );
}
