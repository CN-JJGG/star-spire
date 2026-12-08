/**
 * 科技页（第三页签）—— PrimalChamber.xaml.cs:820-862 DrawMarket。
 * 数据来自 facility 帧（facility.py:98-143 snapshot 的 offers / services），
 * 购买动作是 facility_buy（session.py:547；买完 session 会补发一帧 primal 刷新容量）。
 * 货架卡片走共用的 OfferGrid（与设施族同一套），本文件只排两段的标题。
 */
import { EmptyState, OfferGrid, SectionHeader } from "../../ui/commander";
import type { DehakaFacilityFrame } from "../../protocol/frames";

/** 行 823 —— 两段的标题与字段名。 */
const SECTIONS: { field: "offers" | "services"; title: string }[] = [
  { field: "offers", title: "德哈卡科技研究" },
  { field: "services", title: "进化腔器官扩容" },
];

export function Market({
  facility,
  running,
  onBuy,
}: {
  facility: DehakaFacilityFrame | null;
  running: boolean;
  onBuy: (token: string) => void;
}) {
  if (!facility) {
    // 行 822 —— 没有 facility 快照就不画（原版直接 return）
    return <EmptyState text="科技页需要设施快照（facility 帧）。" />;
  }
  return (
    <>
      {SECTIONS.map((sec) => (
        <div key={sec.field} style={{ marginBottom: 14 }}>
          <SectionHeader title={sec.title} />
          <OfferGrid
            rows={facility[sec.field] ?? []}
            min={300}
            running={running}
            onBuy={onBuy}
            empty="此轮没有可提供的项目。"
          />
        </div>
      ))}
    </>
  );
}
