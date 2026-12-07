#!/usr/bin/env node
/**
 * 逐屏出图：headless Edge（playwright-core，不下载浏览器、不开窗口、不抢焦点），
 * 把每个路由渲染成 PNG 存到 .shots/，并顺带收集 console 错误。
 *
 *   BASE_URL=http://127.0.0.1:8772 node scripts/shots.mjs
 *
 * 退出码：任一路由没渲染出来 → 1。
 */
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots");
const BASE = (process.env.BASE_URL ?? "http://127.0.0.1:8772").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const W = Number(process.env.W ?? 1600);
const H = Number(process.env.H ?? 900);

const ROUTES = [
  ["home", "/home"],
  ["setup", "/setup"],
  ["saves", "/saves"],
  ["settings", "/settings"],
  ["route", "/session/demo/route"],
  ["story", "/session/demo/story"],
  ["shop", "/session/demo/shop"],
  ["inventory", "/session/demo/inventory"],
  ["facility", "/session/demo/facility"],
  ["mengsk", "/session/demo/mengsk"],
  ["primal", "/session/demo/primal"],
  ["console", "/session/demo/console"],
];

const { chromium } = await import("playwright-core");
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
const rows = [];
try {
  for (const [name, route] of ROUTES) {
    // 原版截图是 WPF 在 DPI 缩放下的像素：2560×1600 实际等于 1600×900 CSS × DPR 1.6。
// 对照原版请用 W=1600 H=900 DPR=1.6，而不是把视口直接拉到 2560（那样字号会只有一半）。
const DPR = Number(process.env.DPR ?? 1);
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: DPR });
    const page = await ctx.newPage();
    const errors = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text().split("\n")[0].slice(0, 200)));
    page.on("pageerror", (e) => errors.push("pageerror: " + String(e?.message ?? e).slice(0, 200)));
    let rendered = false;
    try {
      // ?probe=1 关掉帧驱动跳转，否则 route 帧一到就被拽回星图，单屏截不到
      await page.goto(BASE + route + "?probe=1", { waitUntil: "domcontentloaded", timeout: 20000 });
      // 屏不保证带 data-screen；判「#root 里有东西」才是真正的挂载成功
      await page.waitForFunction(
        () => {
          const root = document.querySelector("#root");
          return !!root && root.children.length > 0 && root.getBoundingClientRect().height > 20;
        },
        undefined,
        { timeout: 8000 },
      );
      rendered = true;
      await page.waitForTimeout(1500);
    } catch (e) {
      errors.push("render: " + String(e?.message ?? e).split("\n")[0]);
    }
    const file = path.join(OUT, name + ".png");
    await page.screenshot({ path: file }).catch(() => undefined);
    rows.push({ name, route, rendered, errors: [...new Set(errors)].slice(0, 5), file });
    await ctx.close();
  }
} finally {
  await browser.close();
}
writeFileSync(path.join(OUT, "report.json"), JSON.stringify(rows, null, 2));
for (const r of rows) console.log([r.rendered ? "OK  " : "FAIL", r.name.padEnd(10), r.errors.length ? r.errors[0].slice(0, 100) : ""].join(" "));
process.exit(rows.every((r) => r.rendered) ? 0 : 1);
