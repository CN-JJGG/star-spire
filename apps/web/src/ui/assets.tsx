import { makeStyles } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { pub } from "./paths";

/**
 * RouteChart.cs:24 —— 星图节点的底图就是主菜单星空：缺图时直接回落到它。
 * 所有「有图用图、没图用星空」的地方（RouteIcon、星图背景、空状态插画）都用这个拼路径。
 */
export function routeIcon(path?: string): string {
  return pub(path ? `assets/${path}` : "theme/Blizzard/mainmenustars.png");
}

const useStyles = makeStyles({
  hidden: { position: "absolute", width: 0, height: 0, opacity: 0, pointerEvents: "none" },
});

/** 屏幕切换时把键盘焦点交回根节点，避免焦点停在已卸载的浮窗里（OverlayPanel.cs:51 的同一目的）。 */
export function ScreenFocus({ children }: { children: ReactNode }) {
  const styles = useStyles();
  return (
    <div tabIndex={-1} autoFocus className={styles.hidden} data-screen-focus>
      {children}
    </div>
  );
}
