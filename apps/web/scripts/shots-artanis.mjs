#!/usr/bin/env node
/**
 * 阿塔尼斯相关 UI 的全部出图：议席厅三视图 + 顶栏 / 底栏 / 横幅 / 议席厅 / 货架的特写。
 *
 *   BASE_URL=http://localhost:5183 node scripts/shots-artanis.mjs
 *
 * 三视图靠页面上的 ?council=holo|radar|chart（见 screens/facility/artanis.tsx）。
 * 特写用 clip 裁同一张页面，DPR 1.6 放大看细节。
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots");
const BASE = (process.env.BASE_URL ?? "http://localhost:5183").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const W = 1600;
const H = 900;
const PAGE = "/session/demo/facility?probe=1&commander=artanis";
// 商店：后端回放的样本是雷诺，靠 ?commander= 顶掉商店帧（见 src/dev/commanderPreview.ts）
const SHOP = "/session/demo/shop?probe=1&fixtures=1&commander=";
const COMMANDERS = ["artanis", "raynor", "mengsk", "kerrigan", "stukov", "dehaka"];

const SHOTS = [
  ["artanis-chart", PAGE, undefined],
  ["artanis-topbar", PAGE, { x: 0, y: 0, width: W, height: 56 }],
  ["artanis-dock", PAGE, { x: 0, y: H - 62, width: W, height: 62 }],
  ["artanis-banner", PAGE, { x: 0, y: 56, width: W, height: 100 }],
  ["artanis-council", PAGE, { x: 0, y: 156, width: 1116, height: 530 }],
  ["artanis-shelf", PAGE, { x: 1116, y: 156, width: 484, height: 744 }],
  // 军备库：同一个指挥官皮肤下的另一屏（靠 ?commander= 顶掉会话帧，?fixtures=1 让后端回放）
  ["artanis-inventory", "/session/demo/inventory?probe=1&fixtures=1&commander=artanis", undefined],
  ["artanis-inventory-top", "/session/demo/inventory?probe=1&fixtures=1&commander=artanis", { x: 0, y: 56, width: W, height: 420 }],
  // 商店：六位指挥官各一张（种族语言自检）+ 阿塔尼斯的左栏与货架特写
  ...COMMANDERS.map((id) => ["shop-" + id, SHOP + id, undefined]),
  ["artanis-shop-rail", SHOP + "artanis", { x: 0, y: 56, width: 320, height: 744 }],
  ["artanis-shop-shelf", SHOP + "artanis", { x: 300, y: 56, width: W - 300, height: 744 }],
];

const { chromium } = await import("playwright-core");
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
try {
  for (const [name, route, clip] of SHOTS) {
    const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: clip ? 1.6 : 1 });
    const page = await ctx.newPage();
    const bad = [];
    page.on("response", (r) => r.status() >= 400 && bad.push(r.status() + " " + r.url()));
    try {
      await page.goto(BASE + route, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForTimeout(3200);
      await page.screenshot({ path: path.join(OUT, name + ".png"), clip });
      console.log("OK  ", name, bad.length ? bad.join(" | ") : "");
    } catch (error) {
      console.log("FAIL", name, String(error?.message ?? error).split("\n")[0]);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
