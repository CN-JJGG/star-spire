import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";
const BASE = process.env.BASE_URL ?? "http://127.0.0.1:8830";
const OUT = process.env.OUT ?? "D:/Code/Rust/HSCL/reference/战役与补丁/星际尖塔-开发/star-spire/.acceptance/shots";
const ROUTES = ["home","setup","saves","settings","session/demo/route","session/demo/story","session/demo/shop","session/demo/inventory","session/demo/facility","session/demo/mengsk","session/demo/primal","session/demo/console"];
const VIEWS = [{ tag: "1600", w: 1600, h: 900, dpr: 1 }, { tag: "dpr16", w: 1600, h: 900, dpr: 1.6 }];
mkdirSync(OUT, { recursive: true });
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const report = [];
for (const route of ROUTES) {
  for (const v of VIEWS) {
    const ctx = await b.newContext({ viewport: { width: v.w, height: v.h }, deviceScaleFactor: v.dpr });
    const p = await ctx.newPage();
    const bad = [], errs = [];
    p.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/api/")) bad.push(r.status() + " " + new URL(r.url()).pathname); });
    p.on("console", (m) => { if (m.type() === "error") errs.push(m.text().slice(0, 200)); });
    p.on("pageerror", (e) => errs.push("PAGEERROR " + String(e).slice(0, 200)));
    await p.goto(BASE + "/" + route + "?probe=1", { waitUntil: "domcontentloaded" });
    await p.waitForTimeout(3200);
    const name = route.replace(/\//g, "_") + "-" + v.tag + ".png";
    await p.screenshot({ path: OUT + "/" + name });
    const info = await p.evaluate(() => ({
      dpr: window.devicePixelRatio, w: window.innerWidth, h: window.innerHeight,
      screens: [...document.querySelectorAll("[data-screen]")].map((e) => e.getAttribute("data-screen")),
      text: (document.body.innerText || "").replace(/\s+/g, " ").slice(0, 300),
    }));
    report.push({ route, view: v.tag, file: name, bad: [...new Set(bad)], errs: [...new Set(errs)].slice(0, 5), ...info });
    await ctx.close();
  }
}
await b.close();
console.log(JSON.stringify(report, null, 1));