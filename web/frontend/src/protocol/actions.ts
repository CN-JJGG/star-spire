/**
 * 前端 → 后端的消息契约，与 session.py 的 action 分派表一致。
 * 不在表里的 action 会被后端回 notice"该房间的交互尚未接入。"
 */

import type { Lang } from "../i18n";
import type { RunRequest } from "../screens/setup/types";

/** primal_chamber.PrimalChamber.change 的 op（读的就是这几个键：unit/module/slot/index/targetSlot/target/expression）。 */
export type PrimalOp = "discard" | "save" | "organ" | "swap" | "append" | "remove" | "expression" | "move" | "replace";
export type PrimalExpression = "dominant" | "recessive";

export type Action =
  | { action: "select"; mission: number }
  | { action: "launch"; mission: number; windowed?: boolean }
  | { action: "preview"; mission: number }
  | { action: "skip_battle"; mission: number; floorToken?: number }
  | { action: "choose"; option: string; mission?: number }
  | { action: "sector"; sector: number }
  | { action: "shop" | "refresh" }
  | { action: "reward"; option?: string }
  | { action: "buy" | "lock_tech" | "reroll_shop" | "shop_service"; token: string }
  | { action: "inventory" }
  | { action: "use_material" | "discard_material"; token: string }
  // 分解（德哈卡）：token 来自 inventory 帧，后端把 slay_dehaka_genetics.salvage 的文案原样回给 notice
  | { action: "salvage"; token: string }
  | { action: "facility" | "facility_buy"; token?: string }
  | { action: "allocate"; key: string; step: number }
  | { action: "primal_open"; visit?: number }
  | { action: "primal_edit"; visit?: number; op: PrimalOp; unit?: string; module?: string; slot?: string; index?: number; targetSlot?: string; target?: number; expression?: PrimalExpression }
  | { action: "primal_close"; visit?: number }
  | { action: "mengsk_fiscal"; key?: string }
  | { action: "mengsk_slider"; key: string; level: number }
  | { action: "mengsk_policy"; key?: string }
  | { action: "mengsk_slot"; slot: number; policy: string }
  | { action: "bounty_accept" | "bounty_cancel" | "bounty_refresh"; id?: string }
  | { action: "stored" | "collect"; option?: string }
  | { action: "console"; text: string }
  | { action: "effects" }
  | { action: "briefing" }
  | { action: "event_detail"; key: string }
  | { action: "inspect" }
  // 后端读 option（actions/ 里的 developer 分支）；id/key 是早期写法，保留兼容
  | { action: "start_developer_event"; option?: string; id?: string; key?: string }
  | { action: "developer_shop"; request?: string }
  // 购买后要回到同一页，所以带上 query/page
  | { action: "developer_buy"; token: string; query?: string; page?: number }
  | { action: "developer_play"; mission: number; windowed?: boolean }
  // 练习模式：抄一份临时 run 目录、用 --developer-play 起独立会话（actions/practice.py）
  | { action: "practice"; mission: number; windowed?: boolean }
  | { action: "set_free_select"; enabled: boolean }
  | { action: "save_prompt" }
  | { action: "save_slot"; name: string }
  // 旅程生命周期：后端在转发给会话进程之前拦下（web/backend/slay_web/actions/journey.py）
  | { action: "generate"; request: RunRequest }
  | { action: "load_save"; name?: string; dir?: string }
  // 关闭当前旅程：后端软关闭会话（actions/journey.py 的 close_run），成功后 Runner 回到 idle
  | { action: "close_run" }
  | { action: "set_language"; lang: Lang }
  // 设置页的「开发者」开关：后端写 run.json 并改本局 ctx.slay_config（actions/settings.py）
  | { action: "set_developer_mode"; enabled: boolean }
  // 开发者分组的另两个开关（actions/settings.py 的 _developer_switch）
  | { action: "set_developer_events"; enabled: boolean }
  | { action: "set_developer_skip_battles"; enabled: boolean }
  | { action: "close" };
