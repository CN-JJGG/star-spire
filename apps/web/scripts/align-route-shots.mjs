
import { chromium } from "playwright-core";
const BASE = process.env.BASE_URL ?? "http://127.0.0.1:8815";
const sizes = [[1600, 900], [2560, 1600]];
const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
for (const [W, H] of sizes) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto(BASE + "/session/demo/route?probe=1", { waitUntil: "domcontentloaded" });
  await page.waitForSelector("[data-screen=route]"); await page.waitForTimeout(2000);
  await page.screenshot({ path: ".shots/route-" + W + ".png" });
  await page.locator("[data-screen=route] > div").first().screenshot({ path: ".shots/bar-" + W + ".png" });
  const p = page;
  await p.locator("[data-screen=route] > div").nth(1).locator("button[aria-label*='节点']").first().screenshot({ path: ".shots/node-" + W + ".png" });
  await p.locator("[data-screen=route] > div").nth(2).screenshot({ path: ".shots/dock-" + W + ".png" });
  await ctx.close();
}
await browser.close();
