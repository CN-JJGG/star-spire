import { forwardRef, type ComponentProps, type ReactNode } from "react";
import { HudProvider } from "./hud";
import { Button as MonoButton } from "./monohud";
import type { DockSkin } from "./dock/skins";
import "./dock.css";

/**
 * 局内底栏（RaceDock，RouteHud.cs:14-22 / BridgeWindow.xaml:466-470）—— 开始游戏后切功能分区的那一排导航键。
 *
 * 一颗导航键 = 文案：名字在上、序号在下，整组居中。骨架是 monohud 的 Button（切角底板、锁定角标、
 * 焦点与禁用态都归它），这里只给尺寸与由主题色派生的颜色。
 *
 * 整条严格左右对称：外框居中、每颗等宽、格与格之间只有一条居中的分隔线、两端不画任何装饰，
 * 外框底纹一律以中心轴镜像（见 dock/skins.css）。
 *
 * 皮肤（skin，六套，见 ./dock/skins.css）只换造型：外框底纹、底板切角与底纹、分隔、选中态。
 * 尺寸、命中区、序号位置、选中态语义六套完全一致。
 */

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

export interface DockButtonProps extends Omit<ComponentProps<"button">, "children"> {
  /** 序号，如 "01" */
  index: ReactNode;
  /** 当前停在这一屏：实心主题色 */
  active?: boolean;
  children: ReactNode;
}

/** 底栏上的一颗导航键。动作与换屏都由调用方给，这一层只管长相。 */
export const DockButton = forwardRef<HTMLButtonElement, DockButtonProps>(function DockButton(
  { index, active, className, children, ...props },
  ref,
) {
  return (
    <span className="ss-dock__cell" data-active={active ? "" : undefined}>
      <MonoButton
        ref={ref}
        variant={active ? "primary" : "secondary"}
        className={cx("ss-dock-btn", className)}
        aria-current={active ? "page" : undefined}
        {...props}
      >
        <span className="ss-dock-btn__text">
          <span className="ss-dock-btn__label">{children}</span>
          <span className="ss-dock-btn__idx">{index}</span>
        </span>
      </MonoButton>
    </span>
  );
});

export interface DockBarProps extends ComponentProps<"div"> {
  /** 底栏内容的最宽处（RouteHud 的六钮比四钮宽） */
  maxWidth?: number;
  /** 这一局的主题色（指挥官的强调色）；不给就用整页的 --ss-home-accent */
  accent?: string;
  /** 压在主题色上的字色（暗色主题用浅字）；不给就用整页的 --ss-home-ink */
  ink?: string;
  /** 这一局的皮肤（指挥官的）；不给就是中性的 monohud 原样 */
  skin?: DockSkin | null;
}

/** 51px 的底栏外壳：外框 + 一排 DockButton。monohud 的样式只在 Provider 里生效，所以这里包一层。 */
export function DockBar({ maxWidth, accent, ink, skin, className, style, children, ...props }: DockBarProps) {
  return (
    <div
      {...props}
      className={cx("ss-dock", className)}
      data-skin={skin ?? undefined}
      style={{
        ...style,
        ...(accent ? { ["--ss-home-accent" as string]: accent } : null),
        ...(ink ? { ["--ss-dock-btn-fg-active" as string]: ink } : null),
      }}
    >
      <HudProvider className="ss-dock__hud" detail="full">
        <div className="ss-dock__frame" style={{ maxWidth }}>
          {children}
        </div>
      </HudProvider>
    </div>
  );
}
