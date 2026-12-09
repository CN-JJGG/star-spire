import type { ComponentProps, ReactNode } from "react";
import { AssetImage } from "./AssetImage";
import { HudButton, HudPanel, HudTooltip, type HudTabItem } from "./hud";
import { Button as MonoButton, Frame, Reticle, Tag } from "./monohud";
import "./chart.css";

/**
 * 星图控件（RouteChart.cs / RouteNode.cs 的视觉层）：节点、扇区条、缩放台。
 * 定位与连线几何在 screens/route/layout.ts；这里只管长相，行为由屏幕给。
 *
 * 骨架是 monohud：可选节点套 Reticle（旋转的瞄准环）、状态与危险度是 Tag、名牌是 Frame、
 * 悬停 / 键盘聚焦由 monohud 的锁定角标表达。颜色全取 monohud 的状态色（首领=危险、高危=警告、
 * 可选=主题色、已完成=正常、未解锁=淡），所以整张图跟着本局指挥官的主题色走。
 */

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

export interface StarNodeProps extends Omit<ComponentProps<"button">, "children" | "title"> {
  /** 星球 / 房间图标（相对 public/，走 AssetImage，缺图有占位） */
  icon: string;
  title: ReactNode;
  /** 名字末尾拆出来的阵营（人类 / 异虫 / 星灵），没有就不给 */
  faction?: ReactNode;
  state: "open" | "done" | "locked";
  boss?: boolean;
  risk?: boolean;
  preview?: boolean;
  /** 悬停提示（名字 · 状态） */
  hint: ReactNode;
}

/** 星图上的一颗节点：状态列 + 星球 + 名牌。 */
export function StarNode({ icon, title, faction, state, boss, risk, preview, hint, disabled, style, ...props }: StarNodeProps) {
  const open = state === "open";
  const done = state === "done";
  const disc = (
    <span className="ss-chart-node__disc">
      <AssetImage path={icon} fit="cover" className="ss-chart-node__art" />
    </span>
  );
  return (
    <HudTooltip content={hint} side="top">
      {/* RouteNode.cs:123-124 —— 禁用钮不派发指针事件，提示改挂外层 span */}
      <span className="ss-chart-node__hit">
        <MonoButton
          variant="ghost"
          className="ss-chart-node"
          data-state={state}
          data-boss={boss ? "" : undefined}
          data-risk={risk ? "" : undefined}
          disabled={disabled}
          style={{ pointerEvents: disabled ? "none" : undefined, ...style }}
          {...props}
        >
          <span className="ss-chart-node__body">
            {open ? (
              <Reticle size={86} className="ss-chart-node__reticle">
                {disc}
              </Reticle>
            ) : (
              disc
            )}
            {boss || risk ? (
              /* RouteNode.cs:17/19 —— 首领八边形 / 高危弧线 */
              <svg className="ss-chart-node__perimeter" viewBox="0 0 86 86" aria-hidden="true">
                <path d={boss ? "M 25,2 L 61,2 84,25 84,61 61,84 25,84 2,61 2,25 Z" : "M 10,26 L 20,12 34,6 M 52,6 L 66,12 76,26"} />
              </svg>
            ) : null}
          </span>
          <Frame cut={[8, 0, 8, 0]} className="ss-chart-node__plate">
            {/* 状态与危险度标签在名牌里占一行，整块宽度留给关卡名 */}
            <span className="ss-chart-node__tags">
              <Tag tone={open ? "accent" : done ? "ok" : "idle"}>{open ? "可选" : done ? "已完成" : preview ? "可预览" : "未解锁"}</Tag>
              {boss ? <Tag tone="danger">BOSS</Tag> : risk ? <Tag tone="warn">高危</Tag> : null}
            </span>
            <span className="ss-chart-node__title">{title}</span>
            {faction ? <span className="ss-chart-node__faction">{faction}</span> : null}
          </Frame>
        </MonoButton>
      </span>
    </HudTooltip>
  );
}

/** 航线扇区，当前扇区用底部标记和主题色区分。 */
export function ChartSectorTabs<T extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: readonly HudTabItem<T>[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div className={cx("ss-chart-tabs", className)} role="tablist" aria-label="航线扇区">
      {items.map((item) => (
        <button
          key={item.value}
          type="button"
          role="tab"
          className="ss-chart-tabs__tab"
          aria-selected={item.value === value}
          disabled={item.disabled}
          onClick={() => onChange(item.value)}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

/** 缩放台：缩小 / 定位当前 / 放大。 */
export function ChartZoomBar({
  onZoomOut,
  onFocus,
  onZoomIn,
  className,
}: {
  onZoomOut: () => void;
  onFocus: () => void;
  onZoomIn: () => void;
  className?: string;
}) {
  return (
    <HudPanel className={cx("ss-chart-zoom", className)}>
      <HudButton tone="row" block={false} title="缩小星图" onClick={onZoomOut}>
        －
      </HudButton>
      <HudButton tone="row" block={false} title="聚焦当前可前进星区" onClick={onFocus}>
        定位当前
      </HudButton>
      <HudButton tone="row" block={false} title="放大星图" onClick={onZoomIn}>
        ＋
      </HudButton>
    </HudPanel>
  );
}
