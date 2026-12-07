import route from "./route.json";
import routeFree from "./route_free.json";
import shop from "./shop.json";
import shopLocked from "./shop_locked.json";
import inventory from "./inventory.json";
import facility from "./facility.json";
import choices from "./choices.json";
import briefing from "./briefing.json";
import mengsk from "./mengsk.json";
import primal from "./primal.json";
import developerShop from "./developer_shop.json";
import savePrompt from "./save_prompt.json";
import saveDone from "./save_done.json";
import eventDetail from "./event_detail.json";
import effects from "./effects.json";
import consoleHelp from "./console_help.json";
import { t } from "../i18n";
import type { Action } from "../protocol/actions";

/**
 * 离线开发用的帧。与后端 --fixtures 模式共用同一批 JSON —— 一份数据两处用。
 * 形状来自 session.py 的 emit 参数；尚未用真机存档校准，字段只增不改。
 *
 * choices.json 的叙述带 [ref=] 链接，形状照 event_copy.py:9-10 的 link()
 * （[ref=key][color=RRGGBB][u]文本[/u][/color][/ref]，颜色 7ACEEA 是 narrative() 给单位词的，见 event_copy.py:128），
 * 重点词的 [shake] 来自 narrative()；点链接发 {action:"event_detail", key}，回应帧见 event_detail.json
 * （事件名与键来自 actions/events.py:23-25 的 emit("event_detail",**detail(...))；本文件只留 App 的
 * EventDetail 读的 title/description/related 三个键）。中英文链接文字都指向同一个 item:Colossus，
 * 因为 fixture 的回应帧只有一份、不跟 UI 语言走。
 */
export const frames: Record<string, unknown>[] = [
  { event: "ready", port: 0 },
  route, shop, inventory, facility, choices, briefing, mengsk, primal, developerShop, consoleHelp,
];

export function responses(a: Action): Record<string, unknown> | null {
  switch (a.action) {
    case "shop":
    case "buy":
    case "refresh":
    case "reroll_shop":
    case "shop_service":
      return shop;
    case "lock_tech":
      return shopLocked;
    case "inventory":
    case "use_material":
    case "discard_material":
    case "salvage":
      return inventory;
    case "facility":
    case "facility_buy":
    case "allocate":
      return facility;
    case "mengsk_fiscal":
    case "mengsk_slider":
    case "mengsk_policy":
    case "mengsk_slot":
      return mengsk;
    case "developer_shop":
    case "developer_buy":
      return developerShop;
    case "primal_open":
    case "primal_edit":
      return primal;
    case "select":
    case "sector":
      return route;
    case "set_free_select":
      return routeFree;
    case "launch":
    case "developer_play":
      return { event: "launch", accepted: true };
    // 练习真的会起一个子会话；离线壳只回后端那句起始提示（actions/practice.py）。
    case "practice":
      return { event: "notice", message: t("fixture.practiceNotice") };
    case "save_prompt":
      return savePrompt;
    case "save_slot":
      return saveDone;
    case "event_detail":
      return eventDetail;
    case "effects":
      return effects;
    // 打开帮助弹窗时前端发的空文本命令 = 要 console 帧里的命令表（后端 actions/console.py）。
    case "console":
      return consoleHelp;
    default:
      return null;
  }
}
