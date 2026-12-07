import { chromium } from "playwright-core";
const BASE = "http://127.0.0.1:8830";
const OUT = "D:/Code/Rust/HSCL/reference/战役与补丁/星际尖塔-开发/star-spire/.acceptance/shots";
const ROUTES = ["home","setup","saves","settings","session/demo/route","session/demo/story","session/demo/shop","session/demo/inventory","session/demo/facility","session/demo/mengsk","session/demo/primal","session/demo/console"];
const VIEWS = [{ tag: "1600", w: 1600, h: 900, dpr: 1 }, { tag: "dpr16", w: 1600, h: 900, dpr: 1.6 }];
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const out = [];
for (const route of ROUTES) for (const v of VIEWS) {
  const ctx = await b.newContext({ viewport: { width: v.w, height: v.h }, deviceScaleFactor: v.dpr });
  const p = await ctx.newPage();
  const bad = [], errs = [];
  p.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/api/")) bad.push(r.status() + " " + new URL(r.url()).pathname); });
  p.on("pageerror", (e) => errs.push(String(e).slice(0, 140)));
  await p.goto(BASE + "/" + route, { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(3000);
  let dismissed = false;
  if (route.startsWith("session/")) {
    const hasDialog = await p.evaluate(() => document.body.innerText.includes("手动存档") && document.body.innerText.includes("存档名称"));
    if (hasDialog) { try { await p.getByRole("button", { name: "取消", exact: true }).first().click({ timeout: 1500 }); dismissed = true; await p.waitForTimeout(500); } catch {} }
  }
  await p.waitForTimeout(300);
  await p.screenshot({ path: OUT + "/" + route.replace(/\//g, "_") + "-" + v.tag + ".png" });
  const m = await p.evaluate(() => ({ dpr: window.devicePixelRatio, url: location.pathname, head: (document.body.innerText || "").replace(/\s+/g, " ").slice(0, 90) }));
  out.push({ route, v: v.tag, dismissed, bad: [...new Set(bad)], err: errs[0] ?? null, ...m });
  await ctx.close();
}
await b.close();
console.log(JSON.stringify(out));
