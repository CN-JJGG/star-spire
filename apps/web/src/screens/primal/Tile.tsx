/**
 * 46×46 器官/基因格 —— PrimalChamber.xaml.cs:602-641 SlotTile。
 * 每格一个 src/ui 控件实例：NodeButton 的等价物是 Fluent Button（源码把 Button 的模板
 * 换成纯 ContentPresenter，等于「无外壳的按钮」），底皮是 CommandSkin 的 primal-slot-*。
 */
import { Button, makeStyles, Tooltip } from "@fluentui/react-components";
import { AssetImage, CommandSkin } from "../../ui";
import { ACCENT, QUIET, qualityColor } from "./bits";
import { CYCLE_MIME, type DragCycle } from "./types";

const useStyles = makeStyles({
  /** PrimalChamber.xaml.cs:604 —— Grid 46×46 · Margin 0,1,4,2 */
  root: { position: "relative", display: "inline-block", width: "46px", height: "46px", margin: "1px 4px 2px 0" },
  /** 行 630 —— Button Padding 0 · MinHeight 0 · Cursor Hand，模板只有 ContentPresenter */
  box: {
    position: "relative",
    display: "block",
    width: "46px",
    height: "46px",
    minWidth: 0,
    minHeight: 0,
    padding: 0,
    border: "none",
    borderRadius: 0,
    background: "transparent",
    cursor: "pointer",
  },
  /** 行 612 —— Image Stretch Uniform · Margin 5 */
  art: { position: "absolute", inset: "5px", display: "block" },
  /** 行 615-618 —— 品质条：Height 3 · 贴底 · Margin 5,0,5,3 · CornerRadius 1 */
  strip: { position: "absolute", left: "5px", right: "5px", bottom: "3px", height: "3px", borderRadius: "1px" },
  /** 行 621-625 —— 空槽的「+」：FontSize 18 · 居中 */
  plus: { position: "relative", display: "block", fontSize: "18px", lineHeight: "46px", textAlign: "center" },
});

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
  const s = useStyles();
  const state = hovered
    ? "primal-slot-hover" // 行 368 ApplyHoverVisual
    : selected
      ? "primal-slot-selected"
      : filled
        ? "primal-slot-filled"
        : "primal-slot-empty";

  return (
    <Tooltip content={tip} relationship="description">
      <span
        className={s.root}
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
        <Button
          appearance="transparent"
          aria-label={caption}
          title={tip}
          className={s.box}
          onClick={onActivate}
        >
          <CommandSkin state={state} />
          {filled && icon ? (
            <>
              <span className={s.art}>
                <AssetImage path={icon} fit="contain" width="100%" height="100%" />
              </span>
              <span className={s.strip} style={{ background: qualityColor(quality) }} />
            </>
          ) : (
            <span className={s.plus} style={{ color: selected ? ACCENT : QUIET }}>
              +
            </span>
          )}
        </Button>
      </span>
    </Tooltip>
  );
}
