import { StarNode } from "../../ui";
import type { ChartNode } from "../../protocol/frames";
import { splitFaction } from "./layout";

/**
 * RouteNode.cs —— 星图节点（状态列 + 星球 + 名牌）。
 * 视觉在 ui/chart.tsx 的 StarNode；这里只把帧字段翻成它的 props
 * （状态文字、提示、无障碍名照 RouteNode.cs:11、64-77、123-125）。
 */
export { NodeDiameter, NodeWidth, CenterOffset } from "./layout";
export { splitFaction } from "./layout";

export function RouteNode({
  node,
  icon,
  enabled,
  onInspect,
  onActivate,
}: {
  node: ChartNode;
  /** layout.ts routeIcon() 算好的路径（相对 public/） */
  icon: string;
  /** RouteChart.cs:183 —— open || preview || free，且不在点上后的一次性锁里 */
  enabled: boolean;
  /** 键盘聚焦即高亮相邻连线（RouteChart.cs:186-187） */
  onInspect: (id: number | null) => void;
  /** RouteChart.cs:188 —— 点击发 preview 或 select（session.py:635） */
  onActivate: (id: number) => void;
}) {
  /** RouteNode.cs:64 —— 状态列第一行 */
  const primary = node.state === "open" ? "可选" : node.state === "done" ? "已完成" : node.preview ? "可预览" : "未解锁";
  /** RouteNode.cs:11、104 —— ToolTip 与 AutomationProperties.Name 都是「名字 · 状态」 */
  const status = primary + (node.boss ? " · BOSS" : node.risk ? " · 高危" : "");
  const { title, faction } = splitFaction(node.name);

  return (
    <StarNode
      icon={icon}
      title={title}
      faction={node.playerRace ?? faction}
      state={node.state}
      preview={node.preview}
      boss={node.boss}
      risk={node.risk}
      hint={`${node.name} · ${status}`}
      disabled={!enabled}
      onFocus={() => onInspect(node.id)}
      onBlur={() => onInspect(null)}
      onClick={() => onActivate(node.id)}
      /** RouteNode.cs:125 —— AutomationProperties.Name 只到「名字，状态」；后面的「、……」让量尺寸的探针能认出来 */
      aria-label={`${node.name}，${status}，节点`}
    />
  );
}
