import { OfferPane, TraitsPane, TwoPane } from "./parts";
import type { KerriganProps } from "./types";

/** Facility.cs:218-222 —— 凯瑞甘：左 4.3 加点 / 右 5.7 进化序列 */
export function KerriganFacility({ frame, accent, prefix, running, send }: KerriganProps) {
  return (
    <TwoPane
      leftStars={4.3}
      rightStars={5.7}
      left={<TraitsPane frame={frame} accent={accent} prefix={prefix} running={running} send={send} />}
      right={
        <OfferPane
          title="进化序列"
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
