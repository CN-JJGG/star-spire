/**
 * 预览用：把六个指挥官的设施帧样本（src/fixtures/json/facility.json，取自 docs/frames/facility.jsonl）
 * 按 ?commander=<id> 顶掉会话里的那一帧。
 *
 * 一局会话只有一个指挥官，后端回放也只给「这一局那个指挥官」的设施帧；
 * 不加这个开关，另外五个指挥官的设施页在浏览器里根本截不到图。
 * 只影响带 ?commander= 的地址，正常游玩不经过这里。
 */
import { useEffect } from "react";
import frames from "../fixtures/json/facility.json";
import type { FacilityFrame, Frame, RouteFrame } from "../protocol/frames";
import { frames as frameStore, useFrames } from "../session/store";

const byCommander = new Map<string, FacilityFrame>();
for (const frame of frames as unknown as FacilityFrame[]) {
  if (frame.event === "facility" && frame.commander) byCommander.set(frame.commander, frame);
}

/** 地址上的 ?commander=xxx；不是六个已知指挥官就返回 null。 */
export function previewCommander(): string | null {
  if (typeof location === "undefined") return null;
  const id = new URLSearchParams(location.search).get("commander");
  return id && byCommander.has(id) ? id : null;
}

/** 该指挥官的设施帧样本；没开预览就是 null。 */
export function previewFacilityFrame(id: string | null): FacilityFrame | null {
  return id ? (byCommander.get(id) ?? null) : null;
}

/**
 * 预览时把会话的 route 帧也换成该指挥官：顶栏与底栏（底栏按指挥官出按钮、出主题色）才和被预览的那一页一致，
 * 否则截出来永远是雷诺的导航条。只在带 ?commander= 的地址上生效；请与 ?probe=1 一起用（否则新帧会把屏拽回星图）。
 */
export function usePreviewRouteOverride(): void {
  const id = previewCommander();
  const route = useFrames().route as RouteFrame | null;
  useEffect(() => {
    if (!id || !route || route.commander === id) return;
    frameStore.push({ ...route, commander: id, seq: (route.seq ?? 0) + 1 } as unknown as Frame);
  }, [id, route]);
}
