/**
 * 预览用：地址带 ?briefing= 时，往帧 store 里推一份战前简报样本（docs/frames/briefing.jsonl 的第二行）
 * 和一份星图帧，浏览器里就能单独看选关界面 —— 后端没有进行中的对局时，这屏根本渲染不出来。
 * 只在开发环境、且地址带 ?briefing= 时生效；请与 ?probe=1 一起用（否则帧会把屏拽走）。
 * ?commander=<id> 决定主题色与种族造型（缺省雷诺）。
 */
import { useEffect } from "react";
import briefing from "../fixtures/json/briefing.json";
import route from "../fixtures/json/01-route.json";
import type { Frame } from "../protocol/frames";
import { frames as frameStore, useFrames } from "../session/store";

export function usePreviewBriefing(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const query = new URLSearchParams(location.search);
    if (!query.has("briefing") || state.latest.briefing) return;
    const commander = query.get("commander") ?? "raynor";
    // seq 用时间戳：后端重连会 frames.reset()，重推的帧必须比屏里记下的那一帧新，否则屏会一直等
    const base = Date.now();
    frameStore.push({ ...(route as object), commander, seq: base + 1 } as unknown as Frame);
    // 出图自检用：?kind=首领战斗|高危战斗|普通战斗|已通关 · 试玩 与 ?preview=1 换样本里的场景
    const kind = query.get("kind");
    const preview = query.has("preview") ? { preview: true } : {};
    frameStore.push({ ...(briefing as object), ...(kind ? { kind } : {}), ...preview, seq: base + 2 } as unknown as Frame);
  }, [state]);
}
