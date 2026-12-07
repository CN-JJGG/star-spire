import type { ReactElement } from "react";
import { CardText, FacilityFrame, OfferPane, SectionHeader, TwoPane } from "./parts";
import type { ArtanisProps } from "./types";
import type { ArtanisFacilityFrame } from "../../protocol/frames";

/** Facility.cs:544 —— 四议席的加成说明（顺序即 factions 顺序） */
const EFFECTS = ["部队生命", "攻击速度", "护甲与护盾护甲", "部队伤害"];
/** Facility.cs:542 */
const SEAT_COLORS = ["#38C4FF", "#4AE0A8", "#FFD45C", "#F56C6C"];

/**
 * Facility.cs:557-582 —— 一个议席的座次点：圈数 max(4, ⌈√(count+1)⌉)，
 * 每圈 3+2·ring 个；点亮的个数 = count；未点亮的点 opacity .14。
 */
type FactionRow = ArtanisFacilityFrame["factions"][number];

function seatDots(faction: FactionRow, index: number): ReactElement[] {
  const dots: ReactElement[] = [];
  const rings = Math.max(4, Math.ceil(Math.sqrt(faction.count + 1)));
  let filled = 0;
  for (let ring = 0; ring < rings; ring += 1) {
    const n = 3 + 2 * ring;
    for (let j = 0; j < n; j += 1) {
      const angle = Math.PI - (index + (j + 0.5) / n) * (Math.PI / 4);
      const radius = 62 + (124 * ring) / Math.max(1, rings - 1);
      const size = Math.min(8.5, 62 / rings);
      const lit = filled < faction.count;
      filled += 1;
      dots.push(
        <ellipse
          key={index + "-" + ring + "-" + j}
          cx={290 + radius * Math.cos(angle) * 1.42}
          cy={204 - radius * Math.sin(angle)}
          rx={size / 2}
          ry={size / 2}
          fill={SEAT_COLORS[index]}
          stroke={lit ? "#FFFFFF" : "none"}
          strokeWidth={lit ? 0.6 : 0}
          opacity={lit ? 1 : 0.14}
        />,
      );
    }
  }
  return dots;
}

/** Facility.cs:537-591 BuildCouncilPane —— 达拉姆议席：四道同心弧 + 座次点 + 2 列图例 */
function CouncilPane({ frame, accent, prefix }: { frame: ArtanisFacilityFrame; accent: string; prefix: string }) {
  const factions = frame.factions;
  return (
    <div>
      <SectionHeader title="达拉姆议席" accent={accent} subtitle="亚顿之矛战略共识" />
      <FacilityFrame prefix={prefix}>
        <svg viewBox="0 0 580 220" preserveAspectRatio="xMidYMid meet" role="img" aria-label="达拉姆议席" style={{ display: "block", width: "100%", height: "212px" }}>
          {[62, 104, 146, 188].map((r) => (
            <path
              key={r}
              d={"M " + (290 - r * 1.42) + " 204 A " + r * 1.42 + " " + r + " 0 0 1 " + (290 + r * 1.42) + " 204"}
              fill="none"
              stroke="rgba(118, 212, 255, 0.196)"
              strokeWidth={1}
            />
          ))}
          {factions.map((faction, index) => seatDots(faction, index))}
        </svg>
      </FacilityFrame>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr" }}>
        {factions.map((faction, index) => (
          <FacilityFrame key={faction.key} prefix={prefix} stripe={SEAT_COLORS[index]}>
            <span style={{ display: "block", fontSize: "15px", fontWeight: 600, color: SEAT_COLORS[index] }}>
              {faction.name + "　" + faction.count}
            </span>
            <CardText
              text={EFFECTS[index] + " +" + faction.bonus + (index === 2 ? "" : "%")}
              size={13}
              color="#F0F8FF"
            />
          </FacilityFrame>
        ))}
      </div>
    </div>
  );
}

/** Facility.cs:223-227 —— 阿塔尼斯：左 4.7 议席 / 右 5.3 科技研发所 */
export function ArtanisFacility({ frame, accent, prefix, running, send }: ArtanisProps) {
  return (
    <TwoPane
      leftStars={4.7}
      rightStars={5.3}
      left={<CouncilPane frame={frame} accent={accent} prefix={prefix} />}
      right={
        <OfferPane
          title="亚顿之矛科技研发所"
          rows={frame.offers}
          accent={accent}
          prefix={prefix}
          compact={false}
          running={running}
          columns={2}
          subtitle="每场战斗胜利后更新"
          send={send}
        />
      }
    />
  );
}
