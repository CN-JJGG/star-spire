#!/usr/bin/env node
/**
 * 凯瑞甘相关 UI 的出图：进化腔整屏 + 进化链 / 加减钮 / 头部 / 货架特写，以及斯托科夫的加点页签。
 *
 *   BASE_URL=http://localhost:5183 node scripts/shots-kerrigan.mjs
 *
 * 设施帧靠地址上的 ?commander=<id>（见 src/dev/commanderPreview.ts），不需要后端回放。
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
const PAGE = "/session/demo/facility?probe=1&commander=kerrigan";
const STUKOV = "/session/demo/facility?probe=1&commander=stukov";

const SHOTS = [
  ["kerrigan-facility", PAGE, undefined],
  ["kerrigan-head", PAGE, { x: 0, y: 56, width: 1116, height: 150 }],
  ["kerrigan-chain", PAGE, { x: 0, y: 150, width: 1116, height: 620 }],
  ["kerrigan-ctl", PAGE, { x: 700, y: 150, width: 416, height: 620 }],
  ["kerrigan-shelf", PAGE, { x: 1116, y: 56, width: 484, height: 800 }],
  ["stukov-facility", STUKOV, undefined],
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
