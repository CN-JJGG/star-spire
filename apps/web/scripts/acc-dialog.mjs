import { chromium } from "playwright-core";
const b = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const out = {};
for (const q of ["", "?probe=1"]) {
  const ctx = await b.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  await p.goto("http://127.0.0.1:8830/session/demo/route" + q, { waitUntil: "domcontentloaded" });
  const seen = [];
  for (let i = 0; i < 8; i++) { await p.waitForTimeout(500); seen.push((await p.evaluate(() => document.body.innerText.includes("存档名称"))) ? 1 : 0); }
  out["q=" + (q || "none")] = { sawDialog: seen, text: (await p.evaluate(() => document.body.innerText.replace(/\s+/g, " "))).slice(0, 120) };
  await ctx.close();
}
await b.close();
console.log(JSON.stringify(out, null, 1));
