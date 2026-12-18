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
import route from "../fixtures/json/01-route.json";
import shop from "../fixtures/json/shop.json";
import type { FacilityFrame, Frame, RouteFrame } from "../protocol/frames";
import { frames as frameStore, latestOf, useFrames } from "../session/store";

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

/**
 * 预览时把商店帧也换成该指挥官：商店的立绘、军需官名与种族造型跟着 ?commander= 走，
 * 否则截出来永远是雷诺的军需官（后端回放的商店样本只有一局）。只在开发环境、且地址带 ?commander= 时生效。
 */
/**
 * 预览用：地址带 ?route=1 时往帧 store 里推一份星图样本帧（src/fixtures/json/01-route.json），
 * 浏览器里就能单独看星图 —— 后端没有进行中的对局时，这屏只会停在「正在连接」。
 * 只在开发环境、且地址带 ?route=1 时生效；请与 ?probe=1 一起用。
 */
export function usePreviewRouteFrame(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const query = new URLSearchParams(location.search);
    if (!query.has("route") || state.route) return;
    // seq 用时间戳：后端重连会 frames.reset()，重推的帧必须比屏里记下的那一帧新，否则屏会一直等
    // ?running=1 把样本帧标成「战斗进行中」，用来看 BattleOverlay
    frameStore.push({ ...(route as object), ...(query.has("running") ? { running: true } : {}), seq: Date.now() } as unknown as Frame);
  }, [state]);
}

/**
 * 预览用：地址带 ?shop=1 时往帧 store 里推一份商店样本帧（docs/frames/shop.jsonl）和一份星图帧，
 * 浏览器里就能单独看商店货架 —— 后端没有进行中的对局时，这屏根本渲染不出来。
 * 只在开发环境、且地址带 ?shop=1 时生效；请与 ?probe=1 一起用（否则帧会把屏拽走）。
 */
export function usePreviewShopFrame(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    if (!new URLSearchParams(location.search).has("shop") || state.latest.shop) return;
    const base = Date.now();
    frameStore.push({ ...(route as object), seq: base } as unknown as Frame);
    frameStore.push({ ...(shop as object), seq: base + 1 } as unknown as Frame);
  }, [state]);
}

/**
 * 预览用：地址带 ?victory=1 时往帧 store 里推一份通关结算样本帧，单看结算屏。
 * 可选 ?victoryCommander=<id>（默认 raynor）与 ?victoryPlayed=0（开发者跳关样式）。
 * 只在开发环境生效；请与 ?probe=1 一起用（否则帧会把这屏拽走）。
 */
export function usePreviewVictoryFrame(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const query = new URLSearchParams(location.search);
    if (!query.has("victory") || state.latest.victory) return;
    frameStore.push({
      event: "victory",
      seq: Date.now(),
      commander: query.get("victoryCommander") ?? "raynor",
      mode: "expedition",
      name: "光速爪机之旅",
      seed: 1190702762954369,
      difficulty: "hard",
      battles: 17,
      bosses: 4,
      credits: 1234,
      durationSeconds: 3661,
      played: query.get("victoryPlayed") !== "0",
    } as unknown as Frame);
  }, [state]);
}

/**
 * 预览用：地址带 ?settlement=1 时推一份单关结算样本帧（可带 ?settlementCommander=<id>）。
 * 只在开发环境生效。
 */
export function usePreviewSettlementFrame(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const query = new URLSearchParams(location.search);
    if (!query.has("settlement") || state.latest.settlement) return;
    frameStore.push({
      event: "settlement",
      seq: Date.now(),
      commander: query.get("settlementCommander") ?? "raynor",
      mission: 7,
      title: "解放日",
      sector: "第 1 区域",
      floor: 3,
      boss: query.get("settlementBoss") === "1",
      risk: false,
      reward: 120,
      credits: 1354,
      battles: 3,
      played: query.get("settlementPlayed") !== "0",
    } as unknown as Frame);
  }, [state]);
}

export function usePreviewShopOverride(): void {
  const id = previewCommander();
  const shop = latestOf(useFrames(), "shop");
  useEffect(() => {
    if (!import.meta.env.DEV || !id || !shop || shop.commander === id) return;
    frameStore.push({ ...shop, commander: id, seq: (shop.seq ?? 0) + 1 } as unknown as Frame);
  }, [id, shop]);
}
