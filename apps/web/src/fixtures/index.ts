import type { FixtureScript } from "./session";
import { FRAME_NAMES } from "./frames";
import routeJson from "./json/01-route.json";
import noticeJson from "./json/02-notice.json";
import consoleJson from "./json/03-console.json";

export { FIXTURE_JOURNEYS } from "./journeys";
export { OFFICERS, isPreviewOnly, officerIcon, selectionLabel, type Officer } from "./catalogs";
export { createFixturePlayer, type FixtureScript } from "./session";
export { FRAME_NAMES };

/**
 * 离线回放脚本。`json` 段是手写的两条帧（route 的形状照 session.py:394-407），
 * 保证 Home → 旅程列表在没有任何后端时也能跑；
 * `FRAME_NAMES` 里的文件是 fixtures 代理产出的真实样本，存在就会被一起打包（见 frames.ts）。
 */
export const FIXTURE_SCRIPT: FixtureScript = {
  channels: {
    "01-route.json": [routeJson],
    "02-notice.json": [noticeJson],
    "03-console.json": [consoleJson],
  },
  delayMs: 1200,
};

export const isFixturesEnabled = () => import.meta.env.VITE_FIXTURES === "1";
