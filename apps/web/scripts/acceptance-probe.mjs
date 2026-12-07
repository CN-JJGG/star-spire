import { chromium } from "playwright-core";
const BASE = "http://127.0.0.1:8830";
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const out = {};
async function page(route) {
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const errs = []; p.on("pageerror", (e) => errs.push(String(e).slice(0, 160)));
  await p.goto(BASE + route, { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(2500);
  return { ctx, p, errs };
}
async function text(p) { return (await p.evaluate(() => document.body.innerText.replace(/\s+/g, " "))).slice(0, 400); }
// A. manual save on a fresh route visit
{
  const { ctx, p, errs } = await page("/session/demo/route");
  const before = await text(p);
  await p.getByText("菜单", { exact: true }).first().click();
  await p.waitForTimeout(600);
  const menu = await text(p);
  let clicked = false;
  try { await p.getByText("手动存档", { exact: true }).first().click({ timeout: 2000 }); clicked = true; } catch (e) { clicked = false; }
  await p.waitForTimeout(800);
  out.manualSave = { menuHasSave: menu.includes("手动存档"), clicked, afterClickHasDialog: (await text(p)).includes("存档名称"), errs };
  await ctx.close();
}
// B. chrome on non-route screens
for (const s of ["shop", "inventory", "facility", "mengsk", "primal", "saves", "console"]) {
  const { ctx, p, errs } = await page("/session/demo/" + s);
  const t = await text(p);
  const dock = await p.evaluate(() => [...document.querySelectorAll("button")].map((b) => (b.textContent || "").trim()).filter((x) => ["星图", "商店", "军备库", "佣兵事务所", "帝国财政", "帝国政策"].includes(x)).length);
  out["chrome_" + s] = { topbarMenu: t.includes("菜单"), hasStatic: dock, hasMute: t.includes("静音"), errs };
  await ctx.close();
}
// C. Esc on route opens menu?
{
  const { ctx, p } = await page("/session/demo/route");
  await p.keyboard.press("Escape"); await p.waitForTimeout(500);
  out.escRouteMenu = (await text(p)).includes("继续旅程");
  await ctx.close();
}
// D. route → story via node click
{
  const { ctx, p } = await page("/session/demo/route");
  const nodes = await p.evaluate(() => [...document.querySelectorAll("button[aria-label]")].map((b) => b.getAttribute("aria-label")).slice(0, 20));
  out.routeNodeLabels = nodes;
  await ctx.close();
}
await b.close();
console.log(JSON.stringify(out, null, 1));
