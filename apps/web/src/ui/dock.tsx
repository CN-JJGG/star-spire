import { createContext, forwardRef, useContext, type ComponentProps, type ReactNode } from "react";
import { HudProvider } from "./hud";
import { Button as MonoButton } from "./monohud";
import { DockBtnArt, DockCap, DockSep, type DockSkin } from "./dock/skins";
import "./dock.css";

/**
 * 局内底栏（RaceDock，RouteHud.cs:14-22 / BridgeWindow.xaml:466-470）—— 开始游戏后切功能分区的那一排导航键。
 *
 * 骨架是 monohud 的 Button，细节照 monohud demo 的做法叠（vendor/monohud/apps/demo/src/Bridge.tsx:342-376）：
 * 按钮两侧夹分隔条（只在选中时点亮）、每颗带序号微标签、detail="full" 的按钮刻线。
 * 顶栏与各屏的贴皮按钮、主菜单的 HudButton 都没有这三样，所以这一排和它们一眼能分开。
 *
 * 每个槽位都是「分隔条 + 按钮 + 分隔条」，按钮四角同切、刻线左右镜像 —— 槽位与按钮都中心对称，
 * 选中态换了也只是点亮哪一对分隔条，尺寸不跳。
 *
 * 皮肤（skin，六套，见 ./dock/skins.tsx）只换造型与装饰：外框两端的「耳」、分隔图形、按钮底板上的纹样，
 * 以及四角的切法与底板颜色。尺寸、命中区、序号位置、选中态语义六套完全一致。
 * 皮肤由 DockBar 透过 context 发给每一颗 DockButton（调用方不用逐颗传）。
 */

const cx = (...values: (string | false | null | undefined)[]) => values.filter(Boolean).join(" ");

const SkinContext = createContext<DockSkin | null>(null);

export interface DockButtonProps extends Omit<ComponentProps<"button">, "children"> {
  /** 行首序号，如 "01" */
  index: ReactNode;
  /** 当前停在这一屏：实心主题色 + 两侧分隔条点亮 */
  active?: boolean;
  children: ReactNode;
}

/** 底栏上的一颗导航键。动作与换屏都由调用方给，这一层只管长相。 */
export const DockButton = forwardRef<HTMLButtonElement, DockButtonProps>(function DockButton(
  { index, active, className, children, ...props },
  ref,
) {
  const skin = useContext(SkinContext);
  return (
    <span className="ss-dock__cell" data-active={active ? "" : undefined}>
      <DockSep skin={skin} />
      <MonoButton
        ref={ref}
        variant={active ? "primary" : "secondary"}
        className={cx("ss-dock-btn", className)}
        aria-current={active ? "page" : undefined}
        {...props}
      >
        <DockBtnArt skin={skin} />
        <span className="ss-dock-btn__idx">{index}</span>
        <span className="ss-dock-btn__label">{children}</span>
      </MonoButton>
      <DockSep skin={skin} />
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
        ...(ink ? { ["--ss-home-ink" as string]: ink } : null),
      }}
    >
      <HudProvider className="ss-dock__hud" detail="full">
        <SkinContext.Provider value={skin ?? null}>
          <div className="ss-dock__frame" style={{ maxWidth }}>
            {skin && <DockCap skin={skin} side="l" />}
            {children}
            {skin && <DockCap skin={skin} side="r" />}
          </div>
        </SkinContext.Provider>
      </HudProvider>
    </div>
  );
}
