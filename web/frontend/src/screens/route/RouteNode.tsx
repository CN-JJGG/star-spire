import { Fragment, type ReactNode } from "react";
import { send } from "../../session/connect";
import type { RouteNode } from "../../protocol/events";
import { t, useLang, type Key } from "../../i18n";
import { Rich } from "../story/parts";
import { planetSource } from "./planets";
import { NODE_H, NODE_W } from "./routeLayout";
import { useTip } from "./Tip";

/**
 * 单个星图节点 —— 移植 slay_command_ui.decorate_node()。
 *
 * 这里与 Kivy 不等价：光环、轨道圈与高危红弧是 Kivy canvas Line/Ellipse，
 * 改用 CSS 渐变 + conic-gradient + 边框近似；名称牌边框用 BorderImage 贴图（边 8）。
 * 星球贴图走 planet_source（planets.ts）；勾/叉（marker.points）与 selected/abandoned
 * 两种状态已按 STATUS 表补上。
 * tooltip：Kivy 是 markup=True 的 ServerToolTip（kvui.py:263-268），这里走 ./Tip 的卡片
 * （原生 title 只吃纯文本）。正文与 decorate_node :858-880 一致：名称加粗 = Kivy 的
 * `[b]…[/b]`，其余照原文拼行。节点名（node.name / node.world）是后端帧字段，不进词条表。
 * 事件房正文：有记录时用帧里的 node.event_record（后端已用 slay_events.record_text 渲染，
 * route_view.py 的 chart_snapshot），没有才回落到房间名（slay_command_ui.py:868-871）。
 * 战斗节点的 tooltip：Kivy 用 slay.mission_tooltip_section（slay_command_ui.py:1543）整段替换 AP 原文
 * （worlds/sc2/slay_the_starcraft.py:11497-11593）。帧里的 status/reward/kerrigan/lotv/mutators/
 * blessings/remaining 就是那几段（后端 route_view.battle_tooltip / mission_effects 按同一套表算好）；
 * 未收集清单见 route_view.remaining_locations（:11577-11591），item 带奖励颜色 markup，走 Rich。
 *
 * preview 节点 = 先知视野揭示的场外节点（route_view.py:51 标 preview=true，state 仍是 locked），
 * 原先是「未解锁」的死按钮。现在可点并改发 preview —— battle.py:128-162 会把它翻成
 * inspect（战斗：show_briefing(preview=True)，canSkip=false）或 launch（事件/补给：只读帧）。
 *
 * 锁定节点（state=locked 且非 free/preview）不再用 disabled：Chrome 不给 disabled 元素派发
 * 鼠标事件，tooltip 与点击都收不到。改成 aria-disabled + 点击弹「航线状态」原因（Kivy 的
 * mission_callback 在 :1638-1640 拦截，route_notice :1396-1425 给文案），不向后端发动作。
 *
 * 迷雾节点（帧里的 hidden = slay_expedition.hidden，Kivy slay_command_ui.py:1641-1642）同样拦：
 * can_launch 已经放行（自由选关的旁路也算能启动，slay_the_starcraft.py:3812-3816）也不算数。
 * 例外是 preview —— 先知视野的只读简报是 Kivy 没有的入口（battle.py:128-162），迷雾不拦它。
 *
 * 右键：Kivy 的 mission_callback 只在 `last_touch.button != 'right'` 时 open_briefing
 * （slay_command_ui.py:1666-1672），右键于是落到 launch_original 直接启动（:1673）；
 * 房间类节点（gift/merchant/chest/event）左右键都走同一条 :1646-1654，不进简报。
 * 这里同样：战斗节点右键 = 简报里「开始任务」的那份载荷，房间节点右键 = 左键同一个 select。
 */

// slay_expedition.ROOM_NAMES（:12）的 zhCN 侧；事件房没有记录时 decorate_node 回落到它。
const UNKNOWN_SIGNAL: Key = "route.node.unknownSignal";

// decorate_node :876 的 hints：馈赠 / 商贩有原文，宝箱是空串（正文只剩房间名）。
const ROOM_HINTS: Record<string, Key> = {
  gift: "route.node.giftHint",
  merchant: "route.node.merchantHint",
};

const ROOM_ICON: Record<string, string> = {
  gift: "btn-ability-spearofadun-warpharmonization.png",
  chest: "btn-ability-hornerhan-salvagebonus.png",
  event: "btn-ability-terran-scannersweep-color.png",
  mystery: "btn-ability-terran-scannersweep.png",
  merchant: "btn-tips-mercenary.png",
};

// slay_command_ui.STATUS 的文案；状态色在 route.css 的 --na。
const STATUS: Record<string, Key> = {
  open: "route.legend.open",
  selected: "route.status.selected",
  done: "route.legend.done",
  locked: "route.status.locked",
  abandoned: "route.status.abandoned",
  // slay_command_ui.py:32 的第六个状态；协议暂不发，但别退化成英文 token。
  loading: "route.status.loading",
};

// decorate_node 里剥掉的种族后缀，保留节点身份。
const RACE_SUFFIX = /\s*[（(](?:Terran|Zerg|Protoss|人类|异虫|星灵)[）)]\s*$/i;

// decorate_node 的 marker 以 (center_x, b.y+dp(107)) 为圆心，换到节点内的俯视坐标。
const MARK_X = NODE_W / 2;
const MARK_Y = NODE_H - 107;
const marker = (offsets: [number, number][]) =>
  offsets.map(([x, y]) => `${MARK_X + x},${MARK_Y - y}`).join(" ");
const CHECK = marker([[-7, -2], [-1, -8], [10, 7]]);
const CROSS = marker([[-7, -7], [7, 7], [-7, 7], [7, -7]]);

// mission_tooltip_section 的 status_names（worlds/sc2/slay_the_starcraft.py:11511-11525）；认不出的
// 状态按 Kivy 的 status.upper() 兜底。
const TIP_STATUS: Record<string, [string, string]> = {
  loading: ["正在载入旅途状态", "LOADING RUN STATE"],
  available: ["可选", "AVAILABLE"],
  selected: ["已选中 · 胜利前可重试", "SELECTED - RETRY ALLOWED UNTIL VICTORY"],
  future: ["尚未到达", "FUTURE"],
  completed: ["已通关 · 永久关闭", "COMPLETED - PERMANENTLY CLOSED"],
  abandoned: ["已放弃", "ABANDONED"],
};

/** 帧里没有词条键的文案按中英两套写（与 Route.tsx 的写法一致，词条表不外扩）。 */
const L = (lang: string, zh: string, en: string) => (lang === "enUS" ? en : zh);

/** 突变 / 祝福的一行：名字加粗 + 严重度色（Kivy 的 [b][color=…]），冒号后跟说明。 */
function effectLines(rows: RouteNode["mutators"], lang: string, key: string): ReactNode[] {
  if (!rows?.length) return [L(lang, "- 无", "- None")];
  return rows.map((row, i) => (
    <span key={key + "-" + i}>
      {"- "}<b style={row.color ? { color: "#" + row.color } : undefined}>{row.name}</b>{": "}{row.desc}
    </span>
  ));
}

/**
 * 战斗 tooltip 除任务名外的正文：State / Layer / 胜利奖励 / 凯瑞甘 / 亚顿之矛 / 突变 / 祝福 /
 * 未收集清单，逐段对应 mission_tooltip_section（:11533-11591）。
 */
function battleLines(node: RouteNode, lang: string): ReactNode[] {
  const lines: ReactNode[] = [];
  if (node.status) {
    const status = TIP_STATUS[node.status];
    lines.push(L(lang, "状态", "State") + ": " + (status ? L(lang, status[0], status[1]) : node.status.toUpperCase()));
    lines.push(L(lang, "层数", "Layer") + ": " + (node.layer + 1));
    lines.push(L(lang, "胜利奖励", "Victory reward") + ": +" + (node.reward ?? 0) + " " + L(lang, "军费", "Credits"));
    if (node.kerrigan) lines.push(<b key="kerrigan" style={{ color: "#72E09D" }}>{L(lang, "凯瑞甘可用", "Kerrigan available")}</b>);
    if (node.lotv) lines.push(<b key="spear" style={{ color: "#FFD166" }}>{L(lang, "亚顿之矛可用", "Spear of Adun available")}</b>);
    lines.push(<b key="mutators" style={{ color: "#FF7777" }}>{L(lang, "突变", "Mutators")}</b>);
    lines.push(...effectLines(node.mutators, lang, "mutation"));
    lines.push(<b key="blessings" style={{ color: "#72E09D" }}>{L(lang, "祝福", "Blessings")}</b>);
    lines.push(...effectLines(node.blessings, lang, "blessing"));
  }
  const rows = node.remaining ?? [];
  if (rows.length) {
    // 标题随状态换（:11579-11585）；没有 status 说明 slay 段整段没发，退回 AP 的「未收集地点」。
    const forfeited = node.status === "completed" || node.status === "abandoned";
    lines.push(<b key="items">{node.status
      ? L(lang, forfeited ? "已放弃的物品（可在商店回收）" : "可获得的 Archipelago 物品",
          forfeited ? "Forfeited items (eligible for shop salvage)" : "Available Archipelago items")
      : L(lang, "未收集地点", "Uncollected locations")}</b>);
    rows.forEach((row, i) => lines.push(
      <span key={"item-" + i}>{"- "}{row.name}{" → "}<Rich text={row.item} /></span>));
  }
  return lines;
}

/** decorate_node :858-880 的 tooltip_text 拼法；markup 用 <b>（Kivy 的 `[b]…[/b]`）表达。 */
function tooltipContent(node: RouteNode, lang: string): ReactNode {
  const name = <b>{node.name || node.world}</b>;
  switch (node.kind) {
    case "event":
      // 有记录时 Kivy 直接把 record_text(record) 当正文（:868-871），不拼房间名。
      return node.event_record ? <>{node.event_record}</> : <>{name}{"\n"}{t(UNKNOWN_SIGNAL)}</>;
    case "mystery":
      // :873 的整句提示（不是房间名）。
      return <>{name}{"\n"}{t("route.node.mystery")}</>;
    case "gift":
    case "merchant":
      // :874 先把 tooltip 置成名称，:878 再拼上 [名称, 提示] 两行。
      return <>{name}{"\n"}{t(ROOM_HINTS[node.kind])}</>;
    case "chest":
      // :867 的「非传说遗物三选一，可重抽一次。」随后被 :878 的 name+'' 覆盖，Kivy 最终只剩房间名。
      return name;
    default: {
      // 战斗节点：mission_tooltip_section（worlds/sc2/slay_the_starcraft.py:11497-11593）整段替换
      // AP 原 tooltip；back-end 已按同一套函数算好各段，这里只按 Kivy 的行序拼。
      const lines: ReactNode[] = [name, ...battleLines(node, lang)];
      return <>{lines.map((line, i) => <Fragment key={i}>{i ? "\n" : null}{line}</Fragment>)}</>;
    }
  }
}

/** 房间类节点（decorate_node 的 kind 分支）：左右键行为一致，不进简报。 */
const roomKind = (kind: string) => Boolean(kind) && kind !== "battle";

/**
 * 左键/右键发什么。
 * 左键一律 select —— 后端把战斗节点翻成 inspect 并回简报（battle.py:152-153）。
 * 右键在 Kivy 跳过简报（slay_command_ui.py:1666-1673）；后端用 `windowed` 键区分
 * 「开简报」与「直接启动」（battle.py:160/169），所以右键发的是简报里「开始任务」那份载荷
 * （story/Briefing.tsx:78）。
 * TODO(protocol): Kivy 右键还会跳过 slay_adventure_shop.reveal（:1634-1636），协议里没有该动作。
 */
function nodeAction(node: RouteNode, direct: boolean) {
  if (node.preview) return { action: "preview", mission: node.id } as const;
  if (!direct || roomKind(node.kind)) return { action: "select", mission: node.id } as const;
  return { action: "launch", mission: node.id, windowed: false } as const;
}

/**
 * 锁定 / 迷雾节点的点击提示 = Kivy route_notice 的「航线状态」弹窗（slay_command_ui.py:1396-1425）。
 * 四支文案与 Kivy :1403-1419 同一顺序：completed（:1404-1405）、abandoned（:1406-1407）、
 * future/loading（:1416-1417，末尾列当前可前往）、其余状态（:1418-1419「尚未满足启动条件」）。
 * status 取帧里的 node_status 原值（route_view.battle_tooltip 的 status，Kivy :11533 用的同一个
 * node_status）；迷雾遮住的战斗节点与房间节点不带该键（route_view 不发 tooltip 段），退回
 * future/loading 文案 —— 那正是 Kivy 对这类节点 node_status 的取值。
 * i18n 词条表不归本屏改，先按 Route.tsx 的 L(zh, en) 写法就地给双语（TODO(i18n)）。
 */
function routeNotice(node: RouteNode, available: string[], lang: string): ReactNode {
  const en = lang === "enUS";
  const status = node.status;
  let message: string;
  if (status === "completed") {
    message = en ? "This mission has already been completed. Choose an available node."
      : "该关卡已经完成，请选择标记为“可选”的节点。";
  } else if (status === "abandoned") {
    message = en ? "This branch was closed by your earlier route choice. Choose an available node."
      : "此前的路线选择已关闭这条分支，请选择标记为“可选”的节点。";
  } else if (!status || status === "future" || status === "loading") {
    message = (en ? "Complete the current node first. Available now: " : "请先完成当前节点。当前可前往：")
      + available.join(en ? ", " : "、");
  } else {
    message = en ? "The mission is not ready to launch. Check the connection and mission requirements in the Run Log."
      : "该关卡尚未满足启动条件，请查看运行日志中的连接状态与关卡要求。";
  }
  return (
    <>
      <b>{en ? "Route Status" : "航线状态"}</b>{"\n"}
      {message}
    </>
  );
}

export function RouteNodeView({ node, left, top, available }: { node: RouteNode; left: number; top: number; available: string[] }) {
  const room = ROOM_ICON[node.kind];
  const art = room ? `/assets/icons/${room}` : planetSource(node.world || node.name);
  const caption = node.name.replace(RACE_SUFFIX, "");
  const status = STATUS[node.state] ? t(STATUS[node.state]) : node.state;
  // decorate_node：事件房不画勾/叉。
  const marks = node.kind === "event" ? "" : node.state === "done" ? CHECK : node.state === "abandoned" ? CROSS : "";
  const lang = useLang();
  const tip = useTip();
  const locked = node.state === "locked" && !node.free && !node.preview;
  // Kivy :1641-1642 的 hidden 门；preview 是先知视野的只读简报，Kivy 没有这个动作，不拦。
  const fogged = node.hidden === true && !node.preview;
  const blocked = locked || fogged;

  return (
    <button
      type="button"
      className={`route-node route-node--${node.state}${node.risk ? " route-node--risk" : ""}`}
      style={{ left, top }}
      {...tip.bind(tooltipContent(node, lang))}
      aria-disabled={blocked || undefined}
      onClick={(event) => {
        // 锁定 / 迷雾节点可聚焦、可点，但只解释原因，不替玩家做选择（Kivy mission_callback 的同一分支）。
        if (blocked) return tip.show(event.currentTarget, routeNotice(node, available, lang));
        send(nodeAction(node, false));
      }}
      onContextMenu={(event) => {
        event.preventDefault(); // 右键不进简报，但也不需要浏览器菜单
        if (blocked) tip.show(event.currentTarget, routeNotice(node, available, lang));
        else send(nodeAction(node, true));
      }}
    >
      <span className="route-node__halo" aria-hidden />
      <img className="route-node__art" src={art} alt="" draggable={false} />
      <span className="route-node__ring" aria-hidden />
      <span className="route-node__orbit" aria-hidden />
      {node.risk && <span className="route-node__danger" aria-hidden />}
      {marks && (
        <svg className="route-node__marker" viewBox={`0 0 ${NODE_W} ${NODE_H}`} aria-hidden>
          <polyline points={marks} />
        </svg>
      )}
      <span className="route-node__bridge" aria-hidden />
      <span className="route-node__plaque">
        <span className="route-node__caption">{caption}</span>
        <span className={`route-node__status route-node__status--${node.state}`}>
          {status}{node.risk ? t("route.node.riskTag") : ""}
        </span>
      </span>
      {tip.card}
    </button>
  );
}
