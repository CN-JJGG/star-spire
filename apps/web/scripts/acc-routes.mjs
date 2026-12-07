import { chromium } from "playwright-core";
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const out = {};
for (const r of ["saves", "settings", "session/demo/console", "session/demo/story", "session/demo/route"]) {
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 } });
  const pg = await ctx.newPage();
  await pg.goto("http://127.0.0.1:8830/" + r, { waitUntil: "domcontentloaded" });
  await pg.waitForTimeout(2800);
  out[r] = await pg.evaluate(() => ({ url: location.pathname, screens: [...document.querySelectorAll("[data-screen]")].map((e) => e.getAttribute("data-screen")), head: document.body.innerText.replace(/\s+/g, " ").slice(0, 80) }));
  await ctx.close();
}
await b.close();
console.log(JSON.stringify(out, null, 1));
