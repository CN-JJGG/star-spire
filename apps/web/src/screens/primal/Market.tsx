/**
 * 科技页（第三页签）—— PrimalChamber.xaml.cs:820-862 DrawMarket。
 * 数据来自 facility 帧（facility.py:98-143 snapshot 的 offers / services），
 * 购买动作是 facility_buy（session.py:547；买完 session 会补发一帧 primal 刷新容量）。
 */
import { useState } from "react";
import { AssetImage, CommandSkin } from "../../ui";
import { ACCENT, assetPath, ChamberButton, Line, PrimalPrimary, QUIET } from "./bits";
import type { DehakaFacilityFrame, FacilityQuote } from "../../protocol/frames";

/** 行 823 —— 两段的标题与字段名。 */
const SECTIONS: { field: "offers" | "services"; title: string }[] = [
  { field: "offers", title: "德哈卡科技研究" },
  { field: "services", title: "进化腔器官扩容" },
];

function OfferCard({ row, running, onBuy }: { row: FacilityQuote; running: boolean; onBuy: (token: string) => void }) {
  const [hover, setHover] = useState(false);
  // 行 834 —— eligible 还要 && !running
  const eligible = !running && row.eligible;
  const Buy = eligible ? PrimalPrimary : ChamberButton;
  return (
    <div
      style={{ position: "relative", margin: "4px 10px 10px 0" }}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      <CommandSkin state={hover ? "primal-card-hover" : "primal-card"} />
      <div style={{ position: "relative", display: "flex", flexDirection: "column", padding: "11px 12px" }}>
        <div style={{ display: "flex", marginBottom: "6px" }}>
          <AssetImage path={assetPath(row.icon)} width={38} height={38} fit="contain" style={{ marginRight: "10px", flexShrink: 0 }} />
          {/* 行 851 —— 名称 15.5 SemiBold 白 */}
          <span style={{ fontSize: "15.5px", fontWeight: 600, color: "#ffffff", alignSelf: "center" }}>{row.name}</span>
        </div>
        {/* 行 854 —— 描述 12.8 Quiet；行 841-849 Dock.Bottom —— 描述区吃掉剩余高度 */}
        <div style={{ flex: 1, minHeight: 0 }}>
          <Line size={12.8} color={QUIET}>
            {row.description}
          </Line>
        </div>
        {/* 行 841-849 —— DockPanel.SetDock(buy, Bottom)：整宽并钉在卡片底部 */}
        <Buy disabled={!eligible} style={{ width: "100%", marginTop: "8px" }} onClick={() => onBuy(row.token)}>
          {row.status + "　·　" + row.price + " 军费"}
        </Buy>
      </div>
    </div>
  );
}

export function Market({
  facility,
  columns,
  running,
  onBuy,
}: {
  facility: DehakaFacilityFrame | null;
  columns: number;
  running: boolean;
  onBuy: (token: string) => void;
}) {
  if (!facility) {
    // 行 822 —— 没有 facility 快照就不画（原版直接 return）
    return (
      <Line size={12.5} color={QUIET}>
        科技页需要设施快照（facility 帧）。
      </Line>
    );
  }
  return (
    <div>
      {SECTIONS.map((sec) => {
        const rows = facility[sec.field] ?? [];
        return (
          <div key={sec.field}>
            {/* 行 825-827 —— 段标题 18 Bold Mint · Margin 4,8,4,6 */}
            <div style={{ fontSize: "18px", fontWeight: 700, color: ACCENT, margin: "8px 4px 6px" }}>{sec.title}</div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(" + columns + ", 1fr)" }}>
              {rows.map((row) => (
                <OfferCard key={row.token} row={row} running={running} onBuy={onBuy} />
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
