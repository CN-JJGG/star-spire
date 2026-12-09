#!/usr/bin/env node
/**
 * 星图屏与商店货架出图（查背景是否铺满、商品卡动作区是否贴底对齐）。
 *
 *   VITE_FIXTURES=1 npx vite --config vite.preview.config.ts --port 5183 --strictPort
 *   BASE_URL=http://localhost:5183 node scripts/shots-route.mjs
 *
 * 星图靠 VITE_FIXTURES=1 的离线回放；商店靠 ?shop=1 推样本帧（src/dev/commanderPreview.ts）；?probe=1 关掉帧驱动跳转。
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots");
const BASE = (process.env.BASE_URL ?? "http://localhost:5183").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";

const SHOTS = [
  ["route-1600", "/session/demo/route?probe=1&route=1", { width: 1600, height: 900 }],
  ["route-wide", "/session/demo/route?probe=1&route=1", { width: 2560, height: 1080 }],
  ["route-running", "/session/demo/route?probe=1&route=1&running=1", { width: 1600, height: 900 }],
  ["shop-1600", "/session/demo/shop?probe=1&shop=1", { width: 1600, height: 900 }],
  ["shop-wide", "/session/demo/shop?probe=1&shop=1", { width: 2560, height: 1080 }],
];

const { chromium } = await import("playwright-core");
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
try {
  for (const [name, route, viewport] of SHOTS) {
    const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const bad = [];
    page.on("response", (r) => r.status() >= 400 && bad.push(r.status() + " " + r.url()));
    try {
      await page.goto(BASE + route, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForTimeout(2500);
      // 离线模式的提示框会盖住屏幕中间，先点掉
      const ok = page.getByRole("button", { name: "确定" });
      if (await ok.count()) await ok.first().click().catch(() => undefined);
      await page.waitForTimeout(2500);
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
