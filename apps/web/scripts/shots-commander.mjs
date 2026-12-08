#!/usr/bin/env node
/**
 * 指挥官页出图：设施页六个指挥官 + 帝国财政 / 帝国政策 / 原始进化腔。
 *
 *   BASE_URL=http://127.0.0.1:5184 node scripts/shots-commander.mjs            # 全部
 *   BASE_URL=http://127.0.0.1:5184 node scripts/shots-commander.mjs kerrigan   # 只出某几张
 *
 * 设施页靠 ?commander=<id> 顶掉会话帧（src/dev/commanderPreview.ts），
 * 帝国财政 / 政策 / 进化腔靠 ?fixtures=1 让后端回放（session/connect.ts）。
 * ?probe=1 关掉帧驱动跳转，否则 route 帧一到就被拽回星图。
 */
import { mkdirSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots");
const BASE = (process.env.BASE_URL ?? "http://127.0.0.1:5183").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const W = Number(process.env.W ?? 1600);
const H = Number(process.env.H ?? 900);

const ALL = [
  ["facility-raynor", "/session/demo/facility?probe=1&commander=raynor"],
  ["facility-kerrigan", "/session/demo/facility?probe=1&commander=kerrigan"],
  ["facility-artanis", "/session/demo/facility?probe=1&commander=artanis"],
  ["facility-mengsk", "/session/demo/facility?probe=1&commander=mengsk"],
  ["facility-stukov", "/session/demo/facility?probe=1&commander=stukov"],
  ["facility-dehaka", "/session/demo/facility?probe=1&commander=dehaka"],
  ["mengsk-fiscal", "/session/demo/mengsk?probe=1&fixtures=1&commander=mengsk&page=fiscal"],
  ["mengsk-policy", "/session/demo/mengsk?probe=1&fixtures=1&commander=mengsk&page=policy"],
  ["primal", "/session/demo/primal?probe=1&fixtures=1&commander=dehaka"],
];

const want = process.argv.slice(2);
const ROUTES = want.length ? ALL.filter(([name]) => want.some((w) => name.includes(w))) : ALL;

const { chromium } = await import("playwright-core");
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
try {
  for (const [name, route] of ROUTES) {
    const ctx = await browser.newContext({ viewport: { width: W, height: H } });
    const page = await ctx.newPage();
    const errors = [];
    page.on("console", (m) => m.type() === "error" && errors.push(m.text().split("\n")[0].slice(0, 200)));
    page.on("pageerror", (e) => errors.push("pageerror: " + String(e?.message ?? e).slice(0, 200)));
    let rendered = false;
    try {
      await page.goto(BASE + route, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForFunction(
        () => {
          const root = document.querySelector("#root");
          return !!root && root.children.length > 0 && root.getBoundingClientRect().height > 20;
        },
        undefined,
        { timeout: 8000 },
      );
      rendered = true;
      await page.waitForTimeout(1600);
    } catch (e) {
      errors.push("render: " + String(e?.message ?? e).split("\n")[0]);
    }
    const file = path.join(OUT, name + ".png");
    await page.screenshot({ path: file }).catch(() => undefined);
    console.log([rendered ? "OK  " : "FAIL", name.padEnd(18), errors.length ? errors[0].slice(0, 120) : "", file].join(" "));
    await ctx.close();
  }
} finally {
  await browser.close();
}
