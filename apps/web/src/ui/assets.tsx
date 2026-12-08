import { makeStyles } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { reportGap } from "../diag";
import { pub } from "./paths";

/**
 * Market.cs:79-91 —— ItemArt：后端（inventory.py:10 local_item_icon）给的是本机绝对路径，
 * 取文件名落到 assets/icons 或 assets/effects；两类相对路径要保留层级：
 *   "../slay_stukov_heart/icons/x.png" → Runtime/Archipelago/slay_stukov_heart/icons/x.png（/Runtime 静态路由）
 *   "commanders/x_icon.png"            → assets/commanders/x_icon.png
 */
export function itemArt(icon: string | null | undefined): string {
  if (!icon) return "";
  const path = icon.replace(/\\/g, "/");
  const name = path.slice(path.lastIndexOf("/") + 1);
  const folder = /\/effects\//.test(path) ? "effects" : "icons";
  if (/^https?:\/\//.test(path)) return `assets/icons/${name}`;
  const mod = /^(?:\.\.\/)+(slay_[^/]+)\//.exec(path);
  if (mod) return `Runtime/Archipelago/${mod[1]}/${folder}/${name}`;
  const sub = /(?:^|\/)(commanders|effects)\//.exec(path);
  if (sub) return `assets/${sub[1]}/${name}`;
  return `assets/${folder}/${name}`;
}

/**
 * RouteChart.cs:24 —— 星图节点的底图就是主菜单星空：缺图时直接回落到它。
 * 所有「有图用图、没图用星空」的地方（RouteIcon、星图背景、空状态插画）都用这个拼路径。
 */
export function routeIcon(path?: string): string {
  // 数据里的 Icon 是 mod 内相对路径（"../slay_protoss_expansion/ui/x.png"，Windows 写法），走 itemArt 的取文件名规则。
  // 没有图就返回空串：让调用处显示占位并登记缺口，**不拿星空图顶上**——替补会把缺图藏起来。
  if (!path) {
    reportGap({ kind: "asset", where: "routeIcon", expected: "Icon 字段", got: "空" });
    return "";
  }
  return pub(itemArt(path));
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
