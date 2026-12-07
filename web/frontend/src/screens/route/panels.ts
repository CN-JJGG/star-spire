import type { RouteFrame } from "../../protocol/events";

/**
 * 「商店能不能开」——slay_expedition.merchant_open（slay_expedition.py:827）的直译。
 *
 * 三支原文（同一函数）：
 *   if enabled(ctx): return s.state_ready(ctx)                  # enabled = game_mode == MODE，MODE=expedition（slay_expedition.py:11/:268-269）
 *   if ctx.slay_config.get(developer_mode): return True         # 开发者旁路（:829）
 *   return 当前节点是未完成的商贩
 * 调用点：热键 slay_theme.py:580-587（只查商店，且只在冒险模式下查 —— :585 的 enabled(ctx)）；
 * 顶栏按钮 slay_command_ui.py:1554-1557（无尽模式被 endless_mode 兜底放行）与 :1570-1577。
 *
 * 帧里的 stateReady 是 ctx.slay_state_loaded，adventureMode 是 enabled(ctx)，developerMode 是
 * ctx.slay_config[developer_mode]（session.py 的 route emit 注明来源），所以三支都能严格等价。
 */
export function merchantOpen(route: RouteFrame | null): boolean {
  if (!route) return false;
  if (route.adventureMode === true) return route.stateReady === true;   // :827-828
  if (route.developerMode === true) return true;                       // :829
  // 非冒险模式：开发者旁路之后是「站在未完成的商贩上」（:830-832）。
  return (route.chart ?? []).some((node) => node.state === "selected" && node.kind === "merchant");
}

/**
 * 顶栏商店按钮显不显示。两支原文（slay_command_ui.py 的 build_mission_table）：
 *   动态星图（endless / expedition，:1551-1557）：
 *     available = developer_mode or merchant_open；opacity = available or endless_mode
 *   旧表格（标准模式，:1570-1577）：
 *     available = developer_mode or not adventure_mode or merchant_open
 * 标准模式的 not adventure_mode 恒真，所以那一支一直显示；不可用时宽度归零、藏起来
 * （:1556 的 width=dp(0)），不是置灰 —— 所以这里返回的是「显不显示」。
 */
export function shopAvailable(route: RouteFrame | null): boolean {
  if (!route) return false;
  if (route.adventureMode === true) return route.developerMode === true || merchantOpen(route);
  return true;   // 标准模式（:1574 的 not adventure_mode）与无尽模式（:1553 的 endless 兜底）
}
