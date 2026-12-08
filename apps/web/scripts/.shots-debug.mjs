import { chromium } from "playwright-core";
const BASE = (process.env.BASE_URL ?? "http://localhost:5183").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
try {
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
  const errors = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 300)));
  page.on("pageerror", (e) => errors.push("pageerror: " + String(e?.message ?? e).slice(0, 300)));
  await page.goto(BASE + "/session/demo/facility?probe=1&commander=raynor", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);
  const info = await page.evaluate(() => ({
    grids: [...document.querySelectorAll(".ck-grid")].map((g) => ({ inline: g.getAttribute("style"), computed: getComputedStyle(g).gridTemplateColumns, kids: g.children.length })),
    text: document.body.innerText.slice(0, 400),
  }));
  console.log(JSON.stringify({ errors: errors.slice(0, 6), info }, null, 1));
} finally { await browser.close(); }
