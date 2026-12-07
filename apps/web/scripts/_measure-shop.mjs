import { chromium } from "playwright-core";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
// 商店屏尺寸实测：getBoundingClientRect 逐项对照基线 Market.cs / BridgeWindow.xaml。
// 不依赖后端：/api/** 全部拦截回放固定帧（fixture 的 shop 帧没有 commander 字段，server 不在本任务范围）。
const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".shots", "shop-align");
const BASE = (process.env.BASE_URL ?? "http://127.0.0.1:8817").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const W = Number(process.env.W ?? 1600), H = Number(process.env.H ?? 900);
const TAG = process.env.TAG ?? "before";
const MODE = process.env.MODE ?? "shop";   // shop | dialog | developer

const SHOP = {
  event: "shop", running: false, credits: 1840, creditFloor: 0, refreshPrice: 250,
  refreshToken: "1b2c3d4e5f6a7b8c9d0e1f2a3b", commander: "raynor",
  removePrice: 300, canRefresh: true, developerShop: true,
  removeOptions: [{ token: "t1", name: "火蝠" }, { token: "t2", name: "医疗运输机" }],
  discardOptions: [{ token: "d1", name: "医疗补给" }, { token: "d2", name: "老旧罗盘" }],
  rows: [
    { itemId: "T1", name: "步兵武器等级 1", group: "人类步兵", category: "technology", price: 150, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "所有人类步兵的武器攻击力提高 1 级。", token: "a1", quality: 1, icon: "icons/btn-upgrade-terran-infantryweaponslevel1.png" },
    { itemId: "T2", name: "火蝠", group: "人类单位", category: "technology", price: 200, locked: true, lockUsed: false, canLock: true, eligible: true, bought: false, description: "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。", token: "a2", quality: 3, icon: "icons/btn-unit-terran-firebat.png" },
    { itemId: "T3", name: "医疗运输机", group: "人类单位", category: "technology", price: 275, locked: false, lockUsed: false, canLock: true, eligible: false, bought: false, description: "可空降地面部队并治疗生物单位的运输机。", token: "a3", quality: 3, icon: "icons/btn-unit-terran-medivac.png" },
    { itemId: "O1", name: "器官·甲壳", group: "原始器官", category: "organ", price: 260, locked: false, lockUsed: true, canLock: false, eligible: true, bought: false, description: "第一行：生命值 +10%。\n第二行：护甲 +1。", token: "o1", quality: 6, icon: "icons/btn-upgrade-zerg-organiccarapace.png" },
    { itemId: "R1", name: "超级大和炮", group: "单位遗物", category: "relic", price: 420, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "开场即拥有 1 艘超级大和舰。", token: "r1", quality: 4, icon: "icons/btn-upgrade-terran-shipplatinglevel1.png" },
    { itemId: "R2", name: "老旧罗盘", group: "事件遗物", category: "relic", price: 200, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "本关开局额外获得 500 晶体矿。", token: "r2", quality: 3, icon: "icons/btn-upgrade-protoss-groundarmorlevel1.png" },
    { itemId: "S1", name: "医疗补给", group: "消耗品", category: "consumable", price: 80, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "本关每分钟回复全军 15% 生命值。", token: "s1", quality: 1, icon: "icons/btn-ability-terran-emp-color.png" },
    { itemId: "S2", name: "速效兴奋剂", group: "消耗品", category: "consumable", price: 90, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "本关步兵移动速度 +10%。", token: "s2", quality: 2, icon: "icons/btn-ability-terran-stimpack.png" },
  ],
};
const DEV = {
  event: "developer_shop", request: 1, page: 0, pages: 3, total: 57,
  rows: [
    { name: "步兵武器等级 1", category: "科技", token: "x1", eligible: true, price: 150, description: "所有人类步兵的武器攻击力提高 1 级。", quality: 1, icon: "icons/btn-upgrade-terran-infantryweaponslevel1.png" },
    { name: "火蝠", category: "单位与建筑", token: "x2", eligible: false, price: 200, description: "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。", quality: 3, icon: "icons/btn-unit-terran-firebat.png" },
  ],
};

mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
const errs = [];
page.on("pageerror", (e) => errs.push(String(e?.message ?? e).slice(0, 200)));
page.on("console", (m) => m.type() === "error" && errs.push(m.text().split("\n")[0].slice(0, 200)));
await page.route("**/api/**", async (route) => {
  const url = route.request().url();
  const cors = { "access-control-allow-origin": "*", "content-type": "application/json" };
  const ok = (obj) => route.fulfill({ status: 200, headers: cors, body: JSON.stringify(obj) });
  if (url.includes("/api/health")) return ok({ ok: true, version: "probe" });
  if (url.endsWith("/api/sessions") && route.request().method() === "POST") return ok({ sid: "probe", port: 0 });
  if (url.includes("/frames")) {
    const after = Number(new URL(url).searchParams.get("after") ?? "0");
    const all = [{ event: "route", race: "terran", commander: "raynor" }, { event: "ready" }, SHOP, DEV, DEV, DEV];
    if (after < all.length) return ok({ next: after + 1, frames: [all[after]] });
    await new Promise((r) => setTimeout(r, 1500));
    return ok({ next: after, frames: [] });
  }
  return ok({ ok: true });
});

await page.goto(BASE + "/session/demo/shop?probe=1", { waitUntil: "domcontentloaded", timeout: 20000 });
await page.waitForSelector("[data-screen=shop] [role=img]", { timeout: 15000 });
await page.waitForTimeout(2500);
const out = await page.evaluate(async (mode) => {
  const r = (el) => { if (!el) return null; const b = el.getBoundingClientRect(); return [Math.round((b.x + scrollX) * 10) / 10, Math.round((b.y + scrollY) * 10) / 10, Math.round(b.width * 10) / 10, Math.round(b.height * 10) / 10]; };
  const cs = (el, p) => (el ? getComputedStyle(el)[p] : null);
  const sides = (el, prop) => (el ? ["Top", "Right", "Bottom", "Left"].map((k) => cs(el, prop + k)).join(",") : null);
  const txt = (el) => (el?.textContent ?? "").trim();
  const sub = (host, pred) => { const o = []; for (const el of host.querySelectorAll("*")) if (pred(el)) o.push(el); return o; };
  const root = document.querySelector("[data-screen=shop]");
  const res = { viewport: [innerWidth, innerHeight] };
  const grid = root.querySelector(":scope > div > div");
  res.grid = r(grid); res.gridCols = cs(grid, "gridTemplateColumns");
  const left = grid.children[0], right = grid.children[1];
  res.left = r(left); res.leftMargin = sides(left, "margin");
  res.right = r(right); res.rightMargin = sides(right, "margin");
  const leftDock = left.children[1];
  res.leftDock = r(leftDock); res.leftDockMargin = sides(leftDock, "margin");
  const portrait = sub(left, (el) => el.tagName === "DIV" && /commanders/.test(el.style.backgroundImage || ""))[0];
  res.portrait = r(portrait);
  res.portraitStyle = portrait ? cs(portrait, "borderTopWidth") + "|" + cs(portrait, "borderTopLeftRadius") + "|mb:" + cs(portrait, "marginBottom") : null;
  const officerPanel = sub(portrait, (el) => el.tagName === "DIV" && cs(el, "position") === "absolute" && txt(el).includes("军需官"))[0];
  res.officer = r(officerPanel);
  res.officerLabelFont = officerPanel ? cs(officerPanel.children[0], "fontSize") : null;
  const wallet = sub(leftDock, (el) => el.tagName === "DIV" && el.querySelector("img") && !el.querySelector("button"))[0];
  res.wallet = r(wallet); res.walletPad = sides(wallet, "padding"); res.walletMb = cs(wallet, "marginBottom");
  res.walletIcon = r(wallet && wallet.querySelector("img"));
  const actions = sub(leftDock, (el) => el.tagName === "DIV" && el.querySelectorAll(":scope > button, :scope > * > button").length >= 2 && !el.querySelector("img"))[0];
  const actionButtons = [...actions.querySelectorAll("button")];
  res.actions = r(actions);
  res.actionButtons = actionButtons.map((b) => ({ t: txt(b), rect: r(b), h: cs(b, "height"), mt: cs(b, "marginTop"), mb: cs(b, "marginBottom") }));
  const shelf = right.children[1];
  res.shelf = r(shelf); res.shelfMargin = sides(shelf, "margin"); res.shelfOffsetWidth = shelf.offsetWidth;
  const stack = shelf.firstElementChild;
  res.stack = r(stack); res.stackMargin = sides(stack, "margin");
  const kids0 = [...stack.children].find((d) => d.children.length === 0 && /^(科技|器官)$/.test(txt(d)));
  res.heading = { rect: r(kids0), fs: cs(kids0, "fontSize"), lh: cs(kids0, "lineHeight"), m: sides(kids0, "margin") };
  const wrapTech = kids0 && kids0.nextElementSibling;
  res.wrapTechMb = cs(wrapTech, "marginBottom");
  const lower = [...stack.children].at(-1);
  res.lower = r(lower); res.lowerCols = cs(lower, "gridTemplateColumns"); res.lowerLeftMr = cs(lower.children[0], "marginRight");
  const cards = sub(stack, (el) => el.tagName === "DIV" && el.style.width !== "" && el.querySelector("button"));
  res.cards = cards.map((c) => ({ t: txt(c).slice(0, 10), rect: r(c), m: sides(c, "margin") }));
  const card = cards[0];
  const body = card && [...card.children].find((el) => el.tagName === "DIV");
  res.cardBody = r(body); res.cardBodyPad = sides(body, "padding");
  const icon = card && sub(card, (el) => el.tagName === "SPAN" && el.style.width !== "" && cs(el, "borderRadius") === "2px")[0];
  res.icon = r(icon); res.iconPad = sides(icon, "padding");
  const bar = card && [...card.children].find((el) => el.tagName === "SPAN" && cs(el, "position") === "absolute" && cs(el, "height") === "3px" && cs(el, "top") === "3px");
  res.cardBar = { rect: r(bar), h: cs(bar, "height"), top: cs(bar, "top"), left: cs(bar, "left"), right: cs(bar, "right") };
  const btns = card ? [...card.querySelectorAll("button")] : [];
  const buy = btns.at(-1), hold = btns.length > 1 ? btns.at(-2) : null;
  res.buy = { t: buy ? txt(buy) : null, rect: r(buy), mt: cs(buy, "marginTop"), minH: cs(buy, "minHeight"), h: cs(buy, "height") };
  res.hold = hold ? { t: txt(hold), rect: r(hold), mt: cs(hold, "marginTop"), minH: cs(hold, "minHeight"), h: cs(hold, "height") } : null;
  const lockEl = sub(stack, (el) => el.tagName === "SPAN" && cs(el, "borderTopWidth") === "2px" && /255, 215, 0/.test(cs(el, "borderTopColor")))[0];
  res.lockFrame = lockEl ? { rect: r(lockEl) } : null;
  const title = card && sub(card, (el) => el.tagName === "SPAN" && /步兵武器/.test(txt(el)))[0];
  res.cardTitle = { rect: r(title), fs: cs(title, "fontSize"), lh: cs(title, "lineHeight"), m: sides(title, "margin") };
  const rank = card && sub(card, (el) => el.tagName === "SPAN" && el.style.fontSize === "11.5px")[0];
  res.rankLine = rank ? { rect: r(rank), fs: cs(rank, "fontSize") } : null;
  return res;
}, MODE);
writeFileSync(path.join(OUT, TAG + "-" + MODE + "-" + W + ".json"), JSON.stringify({ tag: TAG, mode: MODE, errs, out }, null, 1));
if (MODE !== "shop") {
  const label = MODE === "developer" ? "全商品商店" : "移除单位";
  await page.locator("[data-screen=shop] button").filter({ hasText: label }).first().click();
  await page.waitForTimeout(1200);
  const dlg = await page.evaluate(() => {
    const r = (el) => { if (!el) return null; const b = el.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; };
    const cs = (el, p) => (el ? getComputedStyle(el)[p] : null);
    const sides = (el, prop) => (el ? ["Top", "Right", "Bottom", "Left"].map((k) => cs(el, prop + k)).join(",") : null);
    const txt = (el) => (el?.textContent ?? "").trim();
    const sub = (host, pred) => { const o = []; for (const el of host.querySelectorAll("*")) if (pred(el)) o.push(el); return o; };
    const surface = [...document.querySelectorAll("[class*=DialogSurface]")].at(-1);
    if (!surface) return { found: false };
    const title = sub(surface, (e) => txt(e) === "移除单位" || txt(e) === "丢弃物品" || txt(e) === "全商品商店")[0];
    const dock = title && title.parentElement;
    const root = dock && dock.children[1];
    const buttons = [...surface.querySelectorAll("button")].map((b) => ({ t: txt(b).slice(0, 8), rect: r(b), m: sides(b, "margin"), pad: sides(b, "padding") }));
    const input = surface.querySelector("input");
    const combo = [...surface.querySelectorAll("[role=combobox], button[aria-haspopup=listbox]")].map((c) => ({ rect: r(c), w: cs(c, "width") }));
    const hint = sub(surface, (e) => e.children.length === 0 && /军费|物品/.test(txt(e)))[0];
    const searchLabel = [...surface.querySelectorAll("*")].find((e) => txt(e) === "搜索" && !sub(e, (c) => txt(c) === "搜索").length);
    const inputWrap = input && input.parentElement;
    const filters = surface.querySelector("input") ? input.closest("[class*=f22iagw]") : null;
    const scroller = sub(surface, (e) => cs(e, "overflowY") === "auto")[0];
    return { found: true, surface: r(surface), margin: sides(surface, "margin"), title: r(title), titleMargin: sides(title, "margin"), dock: r(dock), dockMargin: sides(dock, "margin"), body: r(dockBody(dock)), root: r(root), rootMargin: sides(root, "margin"), buttons, input: input ? { rect: r(input), wrap: r(inputWrap), wrapMargin: sides(inputWrap, "margin"), wrapBorder: cs(inputWrap, "borderTopWidth"), parentMargin: cs(inputWrap, "marginRight") } : null, filters: r(filters), combo, hint: r(hint), hintMargin: sides(hint, "margin"), searchLabel: searchLabel ? { rect: r(searchLabel), mr: cs(searchLabel, "marginRight") } : null, scroller: r(scroller) };
    function dockBody(d) { return d && d.children[1] && d.children[1].children[0]; }
  });
  writeFileSync(path.join(OUT, TAG + "-" + MODE + "-dlg-" + W + ".json"), JSON.stringify(dlg, null, 1));
  console.log("dialog", JSON.stringify(dlg).slice(0, 300));
}
await page.screenshot({ path: path.join(OUT, TAG + "-" + MODE + "-" + W + ".png") });
console.log(TAG, MODE, W, "errors:", errs.length ? errs[0] : "none");
await browser.close();

