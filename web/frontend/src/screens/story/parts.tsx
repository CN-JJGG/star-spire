import type { ReactNode } from "react";
import { send } from "../../session/connect";

/**
 * 故事屏共用的小件（工作流 D）。
 * - assetUrl：Kivy 的贴图名 → 浏览器地址；
 * - Rich：解析本仓库真用到的 Kivy 标记（颜色 / 下划线 / 换行 / [ref=] 链接），按纯文本切开渲染，不用 innerHTML。
 *   标记来源：event_copy.py:9-10 的 link() —— [ref=key][color=RRGGBB][u]文本[/u][/color][/ref]；
 *   event_copy.py:122-128 的 narrative() 再给重点词套 [shake][color=…]…[/color][/shake]，词里的单位会变成
 *   [ref=item:…] 链接（颜色 7ACEEA）；文本里的 [ ] 由 escape_markup（event_copy.py:5-7）写成 &bl; / &br;。
 *   认不出的标记原样留在文本里，不会被吞掉。
 *   点链接发 {action:"event_detail", key}（Kivy 侧是 slay_event_scene.open_link，后端动作见 actions/events.py:23-25）。
 * 缺口(protocol)：同一个 icon 字段有两种写法 —— mission_model 给相对 slay_assets 的路径
 * （slay_mission_briefing.py:78，如 events/x.png），BattleUI/effects.py:136-137 的因子/事件效果给
 * 绝对路径（gear.icon_path 拼 ASSETS，slay_adventure_gear.py:306-308）。要统一得改
 * BattleUI/effects.py 的出口，它不在本次可改范围，所以 assetUrl 继续两种都认。
 */

/** 词条里的 {0}{1} 占位符：数字与后端给的名字进模板，语序留给词条自己。 */
export function fill(text: string, ...values: (string | number)[]): string {
  return values.reduce<string>((out, value, index) => out.replace(`{${index}}`, String(value)), text);
}

const MARKER = "slay_assets/";

/** Kivy 的 ASSETS 挂成 /assets；裸文件名按 Kivy 习惯落在 /assets/icons/。 */
export function assetUrl(name: string | null | undefined): string | null {
  if (!name) return null;
  const path = name.replace(/\\/g, "/");
  if (path.startsWith("/") || path.startsWith("http")) return path;
  const at = path.lastIndexOf(MARKER);
  if (at >= 0) return "/assets/" + path.slice(at + MARKER.length);
  return path.includes("/") ? "/assets/" + path : "/assets/icons/" + path;
}

export interface Segment {
  text: string;
  color: string | null;
  /** [ref=key] 里的 key：这一段的点击会发 event_detail。 */
  key: string | null;
  underline: boolean;
}

// 只认这几种标签；[color=] 的值不是 6 位十六进制就不当标签（与 Kivy 一样留在原文里）。
const TAGS =
  /\[ref=([^\]\n]+)\]|\[\/ref\]|\[color=#?([0-9a-fA-F]{6})\]|\[\/color\]|\[u\]|\[\/u\]|\[b\]|\[\/b\]|\[shake\]|\[\/shake\]/g;
const ENTITIES: [RegExp, string][] = [[/&bl;/g, "["], [/&br;/g, "]"], [/&amp;/g, "&"]];

/** 还原 escape_markup 的转义；&amp; 最后解，免得 &amp;bl; 被当成半个方括号。 */
function unescape(text: string): string {
  return ENTITIES.reduce((out, [pattern, char]) => out.replace(pattern, char), text);
}

/** 把一行里的标记切成段；颜色、链接、下划线各自携带，链接段带 key。 */
export function segments(line: string): Segment[] {
  const out: Segment[] = [];
  let color: string | null = null;
  let key: string | null = null;
  let underline = false;
  let last = 0;
  const push = (end: number) => {
    if (end <= last) return;
    const text = unescape(line.slice(last, end));
    if (text) out.push({ text, color, key, underline });
  };
  TAGS.lastIndex = 0;
  for (let m = TAGS.exec(line); m; m = TAGS.exec(line)) {
    push(m.index);
    last = m.index + m[0].length;
    const tag = m[0];
    if (m[1] !== undefined) key = m[1];
    else if (m[2] !== undefined) color = "#" + m[2].toUpperCase();
    else if (tag === "[/ref]") key = null;
    else if (tag === "[/color]") color = null;
    else if (tag === "[u]") underline = true;
    else if (tag === "[/u]") underline = false;
    // [b] / [shake] 及其结束标记只去掉标记本身：粗体与抖动没有对应的 CSS，不另做样式。
  }
  push(line.length);
  return out;
}

function openDetail(key: string) {
  send({ action: "event_detail", key });
}

/**
 * onRef：换一种 [ref=…] 解析方式。指挥官页的 [ref=starting-unit] 是 Kivy 的
 * on_ref_press 自接的（slay_commander_ui.py:188-190 → show_unit(c['unit'])），键本身不带物品名；
 * 不传就照旧发 event_detail。
 */
export function Rich({ text, onRef }: { text: string; onRef?: (key: string) => void }) {
  const open = onRef ?? openDetail;
  const nodes: ReactNode[] = [];
  let key = 0;
  for (const seg of segments(text)) {
    const target = seg.key;
    seg.text.split("\n").forEach((line, index) => {
      if (index > 0) nodes.push(<br key={key++} />);
      if (!line) return;
      const style = { color: seg.color ?? undefined, textDecoration: seg.underline ? "underline" : undefined };
      if (target) {
        // 卡片本身是 <button>：链接必须自己吃掉点击，否则会连带选中整张卡（Kivy 的 Choice 也是先给 ref）。
        nodes.push(
          <span
            key={key++}
            role="link"
            tabIndex={0}
            className="rich-link"
            style={style}
            onClick={(event) => { event.preventDefault(); event.stopPropagation(); open(target); }}
            onKeyDown={(event) => {
              if (event.key !== "Enter" && event.key !== " ") return;
              event.preventDefault();
              event.stopPropagation();
              open(target);
            }}
          >
            {line}
          </span>,
        );
      } else {
        nodes.push(seg.color || seg.underline ? <span key={key++} style={style}>{line}</span> : line);
      }
    });
  }
  return <>{nodes}</>;
}

// 没有测试框架，开发期跑一次断言（构建产物里被摇掉）。
if (import.meta.env.DEV) {
  const probe = segments("[color=EF8580]甲[/color]乙");
  console.assert(
    probe.length === 2 && probe[0].color === "#EF8580" && probe[0].text === "甲" && probe[1].text === "乙",
    "[story] 富文本解析把颜色段落读错了",
  );
  const link = segments("[ref=item:Colossus][color=7ACEEA][u]巨像[/u][/color][/ref]，后文");
  console.assert(
    link.length === 2 && link[0].key === "item:Colossus" && link[0].color === "#7ACEEA"
      && link[0].text === "巨像" && link[0].underline && link[1].key === null && link[1].text === "，后文",
    "[story] [ref=] 链接没有按 link() 的形状解析出来（event_copy.py:9-10）",
  );
  const escaped = segments("[shake][color=EF8580]血迹斑斑[/color][/shake]&bl;甲&br; &amp;");
  console.assert(
    escaped.length === 2 && escaped[0].text === "血迹斑斑" && escaped[0].color === "#EF8580"
      && escaped[1].text === "[甲] &",
    "[story] [shake] 或 escape_markup 的 &bl;/&br;/&amp; 还原错了",
  );
}
