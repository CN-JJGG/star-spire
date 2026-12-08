/**
 * 遮幅（Masthead）—— PrimalChamber.xaml:103-135。
 * 高度/字号随窗口收缩（PrimalChamber.xaml.cs:289-292）。
 */
import { makeStyles } from "@fluentui/react-components";
import { AssetImage } from "../../ui";
import { JADE, MAST_TRACK, Meter, SUPPLY_ICON, MINERAL_ICON } from "./bits";

const useStyles = makeStyles({
  /** 行 103 —— Height 74 · ClipToBounds · Background #0D1914；外圈 1px #4C7358、底线 #D6AD60 */
  root: {
    position: "relative",
    overflow: "hidden",
    background: "#0d1914",
    border: "1px solid #4c7358",
    boxSizing: "border-box",
  },
  /** 行 104-105 —— 两张底图是 Grid 的直接子元素，按 Grid 撑满（不是按内容撑高） */
  art: { position: "absolute", inset: 0, width: "100%", height: "100%" },
  /** 行 106 —— Border BorderThickness 0,0,0,1 · #D6AD60 · Opacity .55 */
  rule: { position: "absolute", left: 0, right: 0, bottom: 0, height: "1px", background: "#d6ad60", opacity: 0.55 },
  /** 行 108 —— DockPanel Margin 14,4（高度由 inline 的 74-8 给） */
  row: { position: "relative", display: "flex", alignItems: "center", boxSizing: "border-box", margin: "0 14px", padding: "4px 0" },
  /** 行 110 —— 补给框：Background #99101E17 · Border #456E54 · CornerRadius 4 · Padding 10,4 */
  supply: {
    display: "flex",
    flexDirection: "column",
    background: "rgba(16,30,23,0.6)",
    border: "1px solid #456e54",
    borderRadius: "4px",
    padding: "4px 10px",
    marginRight: "10px",
    // WPF 文字默认 line-height=normal（≈1.32em）；body 的无单位 1.321 按 13.5px 家族字号重算，
    // 这里每块文字的 font-size 是 12.5/14.5，line-height 复位成 normal 才与 WPF 行高一致
    lineHeight: "normal",
  },
  supplyTop: { display: "flex", alignItems: "center" },
  /** 行 114 —— FontSize 12.5 SemiBold #DCECE0 */
  capacity: { fontSize: "12.5px", fontWeight: 600, color: "#dcece0" },
  /** 行 119 —— 军费框：Background #991D1A0E · Border #9C8043 · Padding 10,6 */
  walletBox: {
    display: "flex",
    alignItems: "center",
    background: "rgba(29,26,14,0.6)",
    border: "1px solid #9c8043",
    borderRadius: "4px",
    padding: "6px 10px",
    lineHeight: "normal",
  },
  /** 行 122 —— FontSize 14.5 SemiBold #F8D88E */
  wallet: { fontSize: "14.5px", fontWeight: 600, color: "#f8d88e" },
  /** 行 127-129 —— 印章格 48×48 · CornerRadius 6 · 1.5px #88B68C · Background #122119 */
  seal: {
    position: "relative",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    width: "48px",
    height: "48px",
    marginRight: "12px",
    borderRadius: "6px",
    border: "1.5px solid #88b68c",
    background: "#122119",
    boxSizing: "border-box",
    flexShrink: 0,
  },
  /** 行 132 —— FontSize 24 Bold #FFF1C9（窄窗 19，见 .xaml.cs:291） */
  title: { fontWeight: 700, color: "#fff1c9", whiteSpace: "nowrap" },
});

export function Mast({
  height,
  titleSize,
  sealSize,
  used,
  capacity,
  credits,
}: {
  height: number;
  titleSize: number;
  sealSize: number;
  used: number | null;
  capacity: number | null;
  credits: number | null;
}) {
  const s = useStyles();
  const ready = used !== null && capacity !== null;
  return (
    // 行 103 —— Grid Height=74；根节点自带尺寸，再套一层「高度填满格子」的 div 会使 74 失效
    <div className={s.root} style={{ height }}>
      {/* 行 104-105 —— 底图 UniformToFill .68 + 罩色 Fill .78 */}
      <AssetImage
        path="theme/Blizzard/sc2_ui_coop_detail_background_dehaka.png"
        fit="cover"
        className={s.art}
        style={{ opacity: 0.68 }}
      />
      <AssetImage
        path="theme/Blizzard/Primal/primal-mast-bg.png"
        fit="fill"
        className={s.art}
        style={{ opacity: 0.78 }}
      />
      <div className={s.rule} />
      {/* 行 108 —— DockPanel Margin 14,4：高度取满 74 再让出上下 4 */}
      <div className={s.row} style={{ height: height - 8 }}>
        <div className={s.seal}>
          <AssetImage path="assets/commanders/dehaka_icon.png" width={sealSize} height={sealSize} fit="contain" />
        </div>
        <span className={s.title} style={{ fontSize: titleSize + "px" }}>
          原始进化腔
        </span>
        <div style={{ marginLeft: "auto", display: "flex", alignItems: "center" }}>
          <div className={s.supply}>
            <div className={s.supplyTop}>
              <AssetImage path={SUPPLY_ICON} width={15} height={15} fit="contain" style={{ marginRight: "5px" }} />
              <span className={s.capacity}>
                {ready ? `器官容量 ${used} / ${capacity}` : "器官容量 —"}
              </span>
            </div>
            {/* 行 116 —— Height 4 · Width 136 · #7AE8B8 / #23372C */}
            <div style={{ marginTop: "4px" }}>
              <Meter value={used ?? 0} max={Math.max(1, capacity ?? 1)} width={136} height={4} track={MAST_TRACK} fill={JADE} />
            </div>
          </div>
          <div className={s.walletBox}>
            <AssetImage path={MINERAL_ICON} width={16} height={16} fit="contain" style={{ marginRight: "5px" }} />
            <span className={s.wallet}>{credits === null ? "—" : credits + " 军费"}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
