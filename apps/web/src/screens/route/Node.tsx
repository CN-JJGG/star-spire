import { makeStyles } from "@fluentui/react-components";
import { AssetImage, GameTooltip, NodeButton } from "../../ui";
import type { ChartNode } from "../../protocol/frames";
import { NodeDiameter, NodeWidth, splitFaction } from "./layout";

/**
 * RouteNode.cs —— 星图节点（86 直径圆 + 左状态列 + 右名牌），逐项照抄。
 * 尺寸常量取自 layout.ts（RouteNode.cs:9-16），配色取 RouteNode.cs:13-20，状态文字 RouteNode.cs:11、64-77。
 */
export { NodeDiameter, NodeWidth, CenterOffset } from "./layout";
export { splitFaction } from "./layout";

const StatusWidth = 49;
const NameWidth = 108;
/** RouteNode.cs:19 —— NameBacking = ARGB(196, 6, 17, 29)；名字靠它压在星图背景上，缺了就是白字落在星海里看不见 */
const NAMEBACKING = "rgba(6, 17, 29, 0.769)";

const useStyles = makeStyles({
  /** RouteNode.cs:41-43 —— Grid Width=NodeWidth-2，三列 49 / 86 / 108（NodeButton 模板 1px 边吃掉 2px） */
  row: { display: "grid", boxSizing: "border-box", width: `${NodeWidth - 2}px`, gridTemplateColumns: `${StatusWidth}px ${NodeDiameter}px ${NameWidth}px` },
  /** RouteNode.cs:23 —— marker 86×86 */
  marker: { position: "relative", width: "86px", height: "86px" },
  /** RouteNode.cs:26-31 —— 可选态呼吸环：Margin 4 · 1.2px · Opacity .55 */
  halo: { position: "absolute", inset: "4px", borderRadius: "50%", border: "1px solid", opacity: "0.55", pointerEvents: "none" },
  /** RouteNode.cs:32-37 —— 球面 Margin 8；ImageBrush UniformToFill ≈ object-fit cover + 圆形裁切 */
  sphere: { position: "absolute", inset: "8px", borderRadius: "50%", overflow: "hidden", background: "#0b1c2e" },
  /** RouteNode.cs:39-41 —— targetingRing 贴图铺满 86×86 */
  ring: { position: "absolute", inset: "0", pointerEvents: "none" },
  /** RouteNode.cs:43-47 —— boss 八边形 / risk 弧线（Path Stroke） */
  perimeter: { position: "absolute", left: "0", top: "0", pointerEvents: "none" },
  /** RouteNode.cs:51-54 —— 徽章 Grid 24×20，右上角 */
  emblem: { position: "absolute", right: "0", top: "0", width: "24px", height: "20px", pointerEvents: "none" },
  /** RouteNode.cs:56-60 —— risk 的 "!"：11 · Bold · 居中 · Margin 0,3,0,0 */
  bang: { position: "absolute", inset: "0", fontSize: "11px", fontWeight: 700, lineHeight: "20px", textAlign: "center", paddingTop: "3px" },
  /** RouteNode.cs:63-65 —— 状态列右对齐，Margin 0,0,6,0 */
  stateText: { display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "flex-end", marginRight: "6px", lineHeight: "15px" },
  stateLine: { fontSize: "11px" },
  stateBadge: { fontSize: "11px", fontWeight: 600 },
  /** RouteNode.cs:96-102 —— 名牌 Margin 4,0,2,0 · Padding 6,3,5,3 · 左边 2px · CornerRadius 0,3,3,0 */
  plate: { alignSelf: "center", justifySelf: "start", margin: "0 2px 0 4px", padding: "3px 5px 3px 6px", borderLeft: "2px solid", background: NAMEBACKING, borderRadius: "0 3px 3px 0" },
  /** RouteNode.cs:85-90 —— 标题 13 · LineHeight 17 · MaxHeight 51（三行后裁掉） */
  title: { fontSize: "13px", lineHeight: "17px", maxHeight: "51px", overflow: "hidden", display: "-webkit-box", WebkitLineClamp: "3", WebkitBoxOrient: "vertical", wordBreak: "break-word" },
  faction: { fontSize: "11px" },
});

/** RouteNode.cs:39 的 Blizzard("ui_planetpanel_planetselection_selected.png") */
const TARGETING_RING = "theme/Blizzard/ui_planetpanel_planetselection_selected.png";

export function RouteNode({
  node,
  icon,
  race,
  enabled,
  onInspect,
  onActivate,
}: {
  node: ChartNode;
  /** layout.ts routeIcon() 算好的路径（相对 public/） */
  icon: string;
  /** RouteHud.cs:64-65 —— GameTipFrame = "tooltip-" + dockRace，星图提示框跟本局阵营走 */
  race: "terran" | "zerg" | "protoss";
  /** RouteChart.cs:183 —— open || preview || free，且不在点上后的一次性锁里 */
  enabled: boolean;
  /** 键盘聚焦即高亮相邻连线（RouteChart.cs:186-187） */
  onInspect: (id: number | null) => void;
  /** RouteChart.cs:188 —— 点击发 preview 或 select（session.py:635） */
  onActivate: (id: number) => void;
}) {
  const s = useStyles();
  const state = node.state;
  const open = state === "open";
  /** RouteNode.cs:24-25 —— boss 红 / 高危橙 / 可选金 / 已完成青 / 其余 ChartWire */
  const accent = node.boss ? "#ff6671" : node.risk ? "#ffb14d" : open ? "#70e0ff" : state === "done" ? "#52cea8" : "#466c83";
  /** RouteNode.cs:64 —— 状态列第一行 */
  const primary = open ? "可选" : state === "done" ? "已完成" : "未解锁";
  const primaryColor = open ? "lightcyan" : state === "done" ? "#52cea8" : "lightsteelblue";
  /** RouteNode.cs:11、104 —— ToolTip 与 AutomationProperties.Name 都是「名字 · 状态」 */
  const status = primary + (node.boss ? " · BOSS" : node.risk ? " · 高危" : "");
  const { title, faction } = splitFaction(node.name);

  return (
    <GameTooltip frame={`tooltip-${race}`} content={<>{node.name + " · " + status}</>} relationship="description">
      {/* RouteNode.cs:123-124 —— ToolTipService.SetShowOnDisabled：禁用钮不派发指针事件，提示改挂外层 span */}
      <span style={{ display: "inline-flex" }}>
        <NodeButton
          disabled={!enabled}
          onFocus={() => onInspect(node.id)}
          onBlur={() => onInspect(null)}
          onClick={() => onActivate(node.id)}
          /** RouteNode.cs:125 —— AutomationProperties.Name 只到「名字，状态」；后面的「、……」让量尺寸的探针能认出来 */
          aria-label={node.name + "，" + status + "、节点"}
          /** RouteNode.cs:123 —— Width=NodeWidth、不设 Height：模板 1px 边 + 内容 Grid 86，外边正好 245×88；禁用时让指针穿过按钮，span 才收得到 hover */
          style={{ width: NodeWidth, padding: 0, boxSizing: "border-box", pointerEvents: enabled ? undefined : "none" }}
        >
          <div className={s.row}>
            <div className={s.stateText}>
              <span className={s.stateLine} style={{ color: primaryColor }}>{primary}</span>
              {(node.boss || node.risk) && <span className={s.stateBadge} style={{ color: accent }}>{node.boss ? "BOSS" : "高危"}</span>}
            </div>

            <div className={s.marker}>
              {open && <span className={s.halo} style={{ borderColor: accent }} />}
              {/* RouteNode.cs:32-37 —— Fill=RouteIcon · Stroke=accent（可选 2.0 / 其余 1.5） */}
              <span className={s.sphere} style={{ border: `${open ? 2 : 1.5}px solid ${accent}` }}>
                <AssetImage path={icon} fit="cover" style={{ width: "100%", height: "100%", display: "block", border: "none", background: "transparent" }} />
              </span>
              {/* WPF 的 Image 默认 Stretch=Uniform：不写宽高就会按原图 214×214 撑开（目标圈被放大 2.5 倍） */}
              <AssetImage path={TARGETING_RING} className={s.ring} style={{ width: "100%", height: "100%", opacity: state === "locked" ? "0.65" : "1", border: "none", background: "transparent" }} />
              {(node.boss || node.risk) && (
                <>
                  {/* RouteNode.cs:17/19 —— BossPerimeterGeo / RiskPerimeterGeo */}
                  <svg className={s.perimeter} width={NodeDiameter} height={NodeDiameter} viewBox="0 0 86 86" aria-hidden>
                    <path
                      d={node.boss ? "M 25,2 L 61,2 84,25 84,61 61,84 25,84 2,61 2,25 Z" : "M 10,26 L 20,12 34,6 M 52,6 L 66,12 76,26"}
                      fill="none"
                      stroke={accent}
                      strokeWidth={node.boss ? 2.6 : 2.8}
                    />
                  </svg>
                  <div className={s.emblem}>
                    {/* RouteNode.cs:18/20 —— BossBadgeGeo / RiskBadgeGeo，描边 Plaque #071422 */}
                    <svg width={24} height={20} viewBox="0 0 24 20" aria-hidden>
                      <path d={node.boss ? "M 2,5 L 7,9 12,2 17,9 22,5 19,16 5,16 Z" : "M 12,1 L 23,18 1,18 Z"} fill={accent} stroke="#071422" strokeWidth={1} />
                    </svg>
                    {node.risk && !node.boss && <span className={s.bang} style={{ color: "#071422" }}>!</span>}
                  </div>
                </>
              )}
            </div>

            <div className={s.plate} style={{ borderLeftColor: accent }}>
              <div className={s.title} style={{ fontWeight: open ? 600 : 400, color: state === "locked" ? "lightsteelblue" : "aliceblue" }}>
                {title}
              </div>
              {faction && <div className={s.faction} style={{ color: "lightsteelblue" }}>{faction}</div>}
            </div>
          </div>
        </NodeButton>
      </span>
    </GameTooltip>
  );
}
