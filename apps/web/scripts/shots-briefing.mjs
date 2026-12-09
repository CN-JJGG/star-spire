#!/usr/bin/env node
/**
 * 选关界面（战前简报）出图：三个页签 + 三种族造型 + 窄窗。
 *
 *   BASE_URL=http://localhost:5183 node scripts/shots-briefing.mjs
 *
 * 靠页面上的 ?briefing=1 往帧 store 里推样本帧（见 src/dev/briefingPreview.ts），不需要后端对局。
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots");
const BASE = (process.env.BASE_URL ?? "http://localhost:5183").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PAGE = (id) => "/session/demo/story?probe=1&briefing=1&commander=" + id;

const SHOTS = [
  ["briefing-raynor", PAGE("raynor"), null, null],
  ["briefing-raynor-effects", PAGE("raynor"), "本关战斗效果", null],
  ["briefing-raynor-checkpoints", PAGE("raynor"), "检查点奖励", null],
  ["briefing-artanis", PAGE("artanis"), null, null],
  ["briefing-kerrigan", PAGE("kerrigan"), null, null],
  ["briefing-mengsk", PAGE("mengsk"), null, null],
  ["briefing-boss", PAGE("raynor") + "&kind=" + encodeURIComponent("首领战斗"), null, null],
  ["briefing-normal", PAGE("raynor") + "&kind=" + encodeURIComponent("普通战斗"), null, null],
  ["briefing-replay", PAGE("raynor") + "&kind=" + encodeURIComponent("已通关 · 试玩"), null, null],
  ["briefing-preview", PAGE("raynor") + "&preview=1", null, null],
  ["briefing-narrow", PAGE("raynor"), null, { width: 820, height: 900 }],
];

const { chromium } = await import("playwright-core");
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
try {
  for (const [name, route, tab, viewport] of SHOTS) {
    const ctx = await browser.newContext({ viewport: viewport ?? { width: 1600, height: 900 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const bad = [];
    page.on("response", (r) => r.status() >= 400 && bad.push(r.status() + " " + r.url()));
    try {
      await page.goto(BASE + route, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForSelector('[data-story="briefing"]', { timeout: 15000 });
      if (tab) await page.getByRole("tab", { name: tab }).click();
      await page.waitForTimeout(1800);
      await page.screenshot({ path: path.join(OUT, name + ".png") });
      console.log("OK  ", name, bad.length ? bad.join(" | ") : "");
    } catch (error) {
      console.log("FAIL", name, String(error?.message ?? error).split("\n")[0]);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
