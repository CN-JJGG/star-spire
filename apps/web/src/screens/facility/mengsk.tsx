import { OfferPane } from "./parts";
import type { MengskProps } from "./types";

/** Facility.cs:228-231 —— 蒙斯克没有页签，两段货架上下排：权限 4 列 / 军需 3 列 */
export function MengskFacility({ frame, accent, prefix, running, send }: MengskProps) {
  return (
    <>
      <OfferPane
        title="皇家卫队 · 部署权限"
        rows={frame.permissions}
        accent={accent}
        prefix={prefix}
        compact={true}
        running={running}
        columns={4}
        subtitle="永久解锁精英部署"
        send={send}
      />
      <OfferPane
        title="铁巢军需与皇家支援"
        rows={frame.offers}
        accent={accent}
        prefix={prefix}
        compact={false}
        running={running}
        columns={3}
        subtitle="每场战斗胜利后更新"
        send={send}
      />
    </>
  );
}
