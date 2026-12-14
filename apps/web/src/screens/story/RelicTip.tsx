/**
 * 事件相关遗物的悬停说明 —— 事件正文与选项里的 `item:relic::…` 链接。
 *
 * 正文里只能看到名字（Encounter.cs:107 的 Hyperlink），具体效果看不见。点击那份详情
 * （Encounter.cs:52-81）在事件场景里不会开浮窗（xaml.cs:97 的浮窗只在 scene 之外出现），
 * 所以这里补一条悬停 / 聚焦通路，**复用已有的事件详情协议**：
 * 发 `event_detail`（session.py:557-559 → event_copy.py:127 的 detail）拿权威说明，
 * 帧带回 key 后就缓存，同一件遗物第二次悬停不再发请求。
 * 请求带 `source:"hover"`，会话原样回给帧；story 屏据此不把悬停要来的帧当成点击的详情去开浮窗。
 *
 * 卡片只回答一件事：这件遗物具体做什么 —— 品质 + 效果，用项目现有的 monohud DataList 列
 * （与商店选项表、简报的军费拆解同一套控件），不做自制提示框。
 * 触发元素是正文里的原生 button，本来就是 tab 焦点：聚焦即展开、失焦即收起，
 * 展开时 trigger 上挂 aria-describedby 指向 role="tooltip" 的卡片。
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { Action } from "../../protocol/actions";
import type { EventDetailFrame } from "../../protocol/frames";
import { latestOf, useFrames } from "../../session/store";
import { ItemIcon, rankColor, rankName, type DataRows } from "../../ui";
import { DataList, MonohudProvider } from "../../ui/monohud";
import { field, type RefTipBinding } from "./parts";
import "./choices.css";

type Sender = (action: Action) => Promise<void> | void;

/** 说明卡的 DOM id：同一时刻只展开一张，固定 id 就够 trigger 挂 aria-describedby。 */
export const RELIC_TIP_ID = "event-relic-tip";

/** 卡片宽度（与 choices.css 的 .rel-tip 同值）：定宽才夹得住左右边界。 */
const TIP_WIDTH = 320;

/** 事件相关遗物：正文 / 选项里的 ref key 以 `item:relic::` 打头（event_copy.py:9 的 link() 就这么发）。 */
export function isEventRelic(key: string): boolean {
  return key.startsWith("item:relic::");
}

export interface RelicTipAnchor {
  key: string;
  /** 正文里的字（详情还没回来时先当标题） */
  label: string;
  /** 视口坐标：卡片按 place 相对这一点画 */
  left: number;
  top: number;
  place: "above" | "below";
}

const TIP_BELOW_MIN_TOP = 220;

/**
 * 悬停说明的状态机：展开位置 + 按 key 的详情缓存 + 请求去重。
 * 返回的 bind 直接交给 EventText 的 refTip，正文与选项共用同一份。
 */
export function useRelicTip(send: Sender): {
  tip: RelicTipAnchor | null;
  detail: EventDetailFrame | undefined;
  bind: RefTipBinding;
} {
  const frame = latestOf(useFrames(), "event_detail");
  const [cache, setCache] = useState<Record<string, EventDetailFrame>>({});
  const asked = useRef(new Set<string>());
  const [tip, setTip] = useState<RelicTipAnchor | null>(null);

  /** 只有悬停要来的帧进缓存；点击要来的详情照旧走浮窗，别混进来。 */
  useEffect(() => {
    if (!frame || frame.source !== "hover" || typeof frame.key !== "string") return;
    const key = frame.key;
    setCache((prev) => (prev[key] === frame ? prev : { ...prev, [key]: frame }));
  }, [frame]);

  const show = useCallback(
    (key: string, label: string, anchor: HTMLElement) => {
      const rect = anchor.getBoundingClientRect();
      const above = rect.top > TIP_BELOW_MIN_TOP;
      const half = TIP_WIDTH / 2 + 12;
      const viewport = window.innerWidth || TIP_WIDTH + 24;
      const left = Math.min(Math.max(rect.left + rect.width / 2, half), Math.max(half, viewport - half));
      setTip({ key, label, left, top: above ? rect.top - 8 : rect.bottom + 8, place: above ? "above" : "below" });
      if (cache[key] || asked.current.has(key)) return;
      asked.current.add(key);
      // 失败要允许重试：不然一次断线就永远停在「正在读取效果」。
      Promise.resolve(send({ action: "event_detail", key, source: "hover" })).catch(() => asked.current.delete(key));
    },
    [cache, send],
  );

  const hide = useCallback(() => setTip(null), []);

  return {
    tip,
    detail: tip ? cache[tip.key] : undefined,
    bind: { openKey: tip?.key ?? null, describedBy: RELIC_TIP_ID, show, hide, enabled: isEventRelic },
  };
}

/** 说明卡本体：名称 + 品质 + 效果（monohud DataList）。展开时才挂到 body 上。 */
export function RelicTipCard({ tip, detail }: { tip: RelicTipAnchor; detail?: EventDetailFrame }) {
  const quality = typeof detail?.quality === "number" ? detail.quality : 7;
  const effect = field(detail?.description).trim();
  const name = field(detail?.title).trim() || tip.label;
  const rows: DataRows = [
    { label: "品质", value: <span className="rel-tip-rank">{rankName(quality)}</span> },
    { label: "效果", value: <span className="rel-tip-effect">{effect || "正在读取效果…"}</span> },
  ];
  return createPortal(
    <div
      id={RELIC_TIP_ID}
      className="rel-tip"
      role="tooltip"
      data-place={tip.place}
      data-loaded={effect ? "true" : "false"}
      style={{ left: tip.left, top: tip.top, ["--rel-tip-rank" as string]: rankColor(quality) }}
    >
      <div className="rel-tip-head">
        {detail?.icon ? <ItemIcon icon={detail.icon} quality={quality} size={32} /> : null}
        <span className="rel-tip-name">{name}</span>
      </div>
      <MonohudProvider theme="ion" detail="minimal" distortion={0} className="rel-tip-mono">
        <DataList className="rel-tip-data" rows={rows} />
      </MonohudProvider>
    </div>,
    document.body,
  );
}
