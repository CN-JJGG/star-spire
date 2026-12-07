
import { chromium } from "playwright-core";
const BASE = process.env.BASE_URL ?? "http://127.0.0.1:8815";
const W = Number(process.env.W ?? 1600), H = Number(process.env.H ?? 900);
const browser = await chromium.launch({ headless: true, executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" });
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
await page.goto(BASE + "/session/demo/route?probe=1", { waitUntil: "domcontentloaded" });
await page.waitForSelector("[data-screen=route]"); await page.waitForTimeout(2000);
const out = await page.evaluate(() => {
  const R = (el) => { if (!el) return null; const b = el.getBoundingClientRect(); return [Math.round(b.x*10)/10, Math.round(b.y*10)/10, Math.round(b.width*10)/10, Math.round(b.height*10)/10]; };
  const T = (el) => (el?.textContent ?? "").trim().slice(0, 14);
  const scr = document.querySelector("[data-screen=route]");
  const all = [...scr.querySelectorAll("*")];
  const btn = (t) => all.filter((e) => e.tagName === "BUTTON" && T(e) === t).map((b) => ({ rect: R(b), pad: getComputedStyle(b).padding, minW: getComputedStyle(b).minWidth }));
  const res = { viewport: [innerWidth, innerHeight] };
  res.screen = R(scr); res.bar = R(scr.children[0]); res.chart = R(scr.children[1]); res.dock = R(scr.children[2]);
  res.barKids = [...scr.children[0].children].map((c) => R(c));
  res.btn = {};
  for (const t of ["菜单","日志","静音","资料","设置","－","＋","定位当前","星图","商店","军备库","支援"]) res.btn[t] = btn(t);
  const chartDeps = [...scr.children[1].children];
  const overlays = chartDeps.filter((c) => c.tagName === "DIV" && c.children.length >= 1).slice(1);
  res.sectorBar = R(overlays[0]);
  res.sectorFrame = overlays[0] ? R(overlays[0].firstElementChild) : null;
  res.sectorTabs = overlays[0] ? [...overlays[0].querySelectorAll("button")].map((b) => ({ t: T(b), rect: R(b) })) : null;
  const zoom = chartDeps[chartDeps.length - 1];
  res.zoomBox = { rect: R(zoom), pad: getComputedStyle(zoom).padding };
  const pill = all.find((e) => e.tagName === "DIV" && /^4px 11px$/.test(getComputedStyle(e).padding));
  res.creditsPill = pill ? { rect: R(pill), pad: getComputedStyle(pill).padding } : null;
  const sup = all.find((e) => /^支援/.test(T(e)) && e.children.length === 0);
  res.supportLabel = sup ? R(sup) : null;
  const strip = sup ? sup.parentElement : null;
  res.strip = R(strip);
  res.stripKids = strip ? [...strip.children].slice(0, 3).map((c) => ({ t: T(c), rect: R(c) })) : null;
  const nodes = [...scr.querySelectorAll("button[aria-label]")].filter((e) => /，/.test(e.getAttribute("aria-label") || ""));
  res.nodeCount = nodes.length;
  const n0 = nodes[0];
  res.node0 = n0 ? {
    btn: R(n0),
    icon: [...n0.querySelectorAll("img,span[role=img]")].map((e) => ({ tag: e.tagName, src: (e.getAttribute("src")||"").split("/").pop(), rect: R(e), fit: getComputedStyle(e).objectFit })),
  } : null;
  const dockChain = [];
  let n = scr.children[2];
  for (let i = 0; i < 4 && n; i++) { dockChain.push({ tag: n.tagName, rect: R(n), maxW: getComputedStyle(n).maxWidth, mar: getComputedStyle(n).margin }); n = n.firstElementChild; }
  res.dockChain = dockChain;
  res.dockBtnBorders = [...scr.children[2].querySelectorAll("button")].slice(0, 2).map((b) => ({ t: T(b), kid: [...b.children].map((c) => R(c)) }));
  const badge = all.find((e) => e.tagName === "SPAN" && /^[1-6]$/.test(T(e)) && getComputedStyle(e).position === "absolute");
  res.badge = badge ? { rect: R(badge), parent: R(badge.parentElement), cs: getComputedStyle(badge).cssText ? getComputedStyle(badge).width : "" } : null;
  const empty = all.find((e) => T(e) === "＋" && e.tagName === "DIV");
  res.emptyCell = empty ? { rect: R(empty), parent: R(empty.parentElement) } : null;
  return res;
});
console.log(JSON.stringify(out));
await page.screenshot({ path: ".shots/route-" + W + ".png" });
await browser.close();