import type { JourneySummary } from "../session/http";

/**
 * /api/journeys 的离线样本。字段取 CampaignRuntime.Saves() 产出的形状
 * （PORT-CONTRACT §2 表格）；没有真实样本时先给两场比赛，足以让 Home / Saves 渲染。
 */
export const FIXTURE_JOURNEYS: { items: JourneySummary[] } = {
  items: [
    {
      id: "2026-12-05T21-42-10_raynor_4471",
      name: "星区远征",
      mode: "expedition",
      player: "Player",
      seed: 4471,
      lastPlayed: "2026-12-05T21:42:10+08:00",
      created: "2026-12-05T19:03:52+08:00",
      commander: "raynor",
    },
    {
      id: "2026-12-04T22-15-03_kerrigan_9207",
      name: "虫群试炼",
      mode: "adventure",
      player: "Player",
      seed: 9207,
      lastPlayed: "2026-12-04T22:15:03+08:00",
      created: "2026-12-04T20:55:47+08:00",
      commander: "kerrigan",
    },
  ],
};
