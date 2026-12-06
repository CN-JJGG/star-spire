import type { RouteFrame } from "../../protocol/events";
import { useSession } from "../../session/store";

/**
 * 「商店/仓库现在能不能开」——slay_expedition.merchant_open（slay_expedition.py:827）的直译。
 *
 * 三支原文（同一函数）：
 *   if enabled(ctx): return s.state_ready(ctx)                  # enabled = game_mode == MODE，MODE='expedition'（slay_expedition.py:11/:268-269）
 *   if ctx.slay_config.get('developer_mode'): return True       # 开发者旁路（:829）
 *   return 当前节点是未完成的商贩
 * 调用点：热键 slay_theme.py:580-587（只查商店，且只在冒险模式下查 —— :585 的 enabled(ctx)）；
 * 顶栏按钮 slay_command_ui.py:1554-1557（无尽模式被 endless_mode 兜底放行）与 :1570-1577。
 *
 * 帧里的 stateReady 是 ctx.slay_state_loaded，adventureMode 是 enabled(ctx)，developerMode 是
 * ctx.slay_config['developer_mode']（session.py 的 route emit 注明来源），所以三支都能严格等价。
 */
export function merchantOpen(route: RouteFrame | null): boolean {
  if (!route) return false;
  if (route.adventureMode === true) return route.stateReady === true;   // :827-828
  if (route.developerMode === true) return true;                       // :829
  // 非冒险模式：开发者旁路之后是「站在未完成的商贩上」（:830-832）。
  return (route.chart ?? []).some((node) => node.state === "selected" && node.kind === "merchant");
}

/**
 * slay_theme.py:580-587 的热键门槛：state_ready 且（非冒险模式或 merchant_open）。
 * 帧里的 stateReady 就是 ctx.slay_state_loaded（state_ready 的「未启用 slay 时恒真」那一支不在帧里，
 * 本仓库的会话都是启用了 slay 的，所以按加载完成判定）。
 */
export function panelsOpen(route: RouteFrame | null): boolean {
  if (!route || route.stateReady !== true) return false;
  return route.adventureMode !== true || merchantOpen(route);
}

/** App.tsx 的 F2/F3 接线点用这个（面板一挂上就能读）。 */
export function usePanelsOpen(): boolean {
  return panelsOpen(useSession().route);
}
