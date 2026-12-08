/**
 * 46×46 器官/基因格 —— PrimalChamber.xaml.cs:602-641 SlotTile。
 * 外形是一颗被膜包着的细胞（primal.css 的 .pm-cell-btn）；
 * 拖拽 / 右键卸下 / 悬停上报 / 提示气泡全部照旧。
 */
import { Tooltip } from "@fluentui/react-components";
import { AssetImage } from "../../ui";
import { rankColor } from "../../ui/commander";
import { vars } from "./bits";
import { CYCLE_MIME, type DragCycle } from "./types";

export interface SlotTileProps {
  caption: string;
  icon?: string;
  filled: boolean;
  selected: boolean;
  quality: number;
  hovered: boolean;
  tip: string;
  /** 拖拽载荷；null = 不可拖（PrimalChamber.xaml.cs:635 只在已装配时 Draggable）。 */
  drag?: DragCycle | null;
  onActivate: () => void;
  onHover: (on: boolean) => void;
  onDrop?: (cycle: DragCycle) => void;
  /** 右键（行 639 onRightClick）。 */
  onUnload?: () => void;
}

export function SlotTile({
  caption,
  icon,
  filled,
  selected,
  quality,
  hovered,
  tip,
  drag,
  onActivate,
  onHover,
  onDrop,
  onUnload,
}: SlotTileProps) {
  return (
    <Tooltip content={tip} relationship="description">
      <span
        className="pm-cell"
        data-on={selected || hovered ? "true" : undefined}
        draggable={!!drag}
        onDragStart={(e) => {
          if (!drag) return;
          e.dataTransfer.setData(CYCLE_MIME, JSON.stringify(drag));
          e.dataTransfer.effectAllowed = "move";
        }}
        onDragOver={(e) => {
          if (!onDrop) return;
          e.preventDefault();
          e.dataTransfer.dropEffect = "move";
        }}
        onDrop={(e) => {
          if (!onDrop) return;
          e.preventDefault();
          const raw = e.dataTransfer.getData(CYCLE_MIME);
          if (!raw) return;
          try {
            onDrop(JSON.parse(raw) as DragCycle);
          } catch {
            // 非法载荷直接丢弃（对应行 357 的 GetDataPresent 判空）
          }
        }}
        onMouseEnter={() => onHover(true)}
        onMouseLeave={() => onHover(false)}
        onContextMenu={(e) => {
          if (!onUnload) return;
          e.preventDefault();
          onUnload();
        }}
      >
        <button
          type="button"
          className="pm-cell-btn"
          aria-label={caption}
          data-empty={filled ? undefined : "true"}
          data-selected={selected ? "true" : undefined}
          data-hovered={hovered ? "true" : undefined}
          onClick={onActivate}
          style={vars({ "--ck-rank": filled ? rankColor(quality) : undefined })}
        >
          {filled && icon ? <AssetImage path={icon} fit="contain" /> : <span className="pm-cell-plus">+</span>}
        </button>
      </span>
    </Tooltip>
  );
}
