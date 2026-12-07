import { chromium } from "playwright-core";
const BASE = "http://127.0.0.1:8772";
const ROUTES = ["/home","/setup","/saves","/settings","/session/demo/route","/session/demo/story","/session/demo/shop","/session/demo/inventory","/session/demo/facility","/session/demo/mengsk","/session/demo/primal","/session/demo/console"];
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
for (const route of ROUTES) {
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const bad = new Set();
  p.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/api/")) bad.add(r.status() + " " + new URL(r.url()).pathname); });
  await p.goto(BASE + route + "?probe=1", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(2200);
  if (bad.size) console.log(route, "->", [...bad].join(" | "));
  await ctx.close();
}
await b.close();
