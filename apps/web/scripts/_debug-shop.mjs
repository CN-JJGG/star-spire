import { chromium } from "playwright-core";
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const browser = await chromium.launch({ headless: true, executablePath: EDGE });
const SHOP = { event: "shop", running: false, credits: 1840, creditFloor: 0, refreshPrice: 250, refreshToken: "tbz", commander: "raynor", removePrice: 300, canRefresh: true, developerShop: true,
  removeOptions: [{ token: "t1", name: "火蝠" }, { token: "t2", name: "医疗运输机" }], discardOptions: [{ token: "d1", name: "医疗补给" }],
  rows: [
    { itemId: "T1", name: "步兵武器等级 1", group: "人类步兵", category: "technology", price: 150, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "所有人类步兵的武器攻击力提高 1 级。", token: "a1", quality: 1, icon: "icons/btn-upgrade-terran-infantryweaponslevel1.png" },
    { itemId: "T2", name: "火蝠", group: "人类单位", category: "technology", price: 200, locked: true, lockUsed: false, canLock: true, eligible: true, bought: false, description: "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。", token: "a2", quality: 3, icon: "icons/btn-unit-terran-firebat.png" },
    { itemId: "T3", name: "医疗运输机", group: "人类单位", category: "technology", price: 275, locked: false, lockUsed: false, canLock: true, eligible: false, bought: false, description: "可空降地面部队并治疗生物单位的运输机。", token: "a3", quality: 3, icon: "icons/btn-unit-terran-medivac.png" },
    { itemId: "R1", name: "超级大和炮", group: "单位遗物", category: "relic", price: 420, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "开场即拥有 1 艘超级大和舰。", token: "r1", quality: 4, icon: "icons/btn-upgrade-terran-shipplatinglevel1.png" },
    { itemId: "R2", name: "老旧罗盘", group: "事件遗物", category: "relic", price: 200, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "本关开局额外获得 500 晶体矿。", token: "r2", quality: 3, icon: "icons/btn-upgrade-protoss-groundarmorlevel1.png" },
    { itemId: "S1", name: "医疗补给", group: "消耗品", category: "consumable", price: 80, locked: false, lockUsed: false, canLock: false, eligible: true, bought: false, description: "本关每分钟回复全军 15% 生命值。", token: "s1", quality: 1, icon: "icons/btn-ability-terran-emp-color.png" },
  ] };
for (const [w, h] of [[1600, 900], [2560, 1600]]) {
  const browser2 = await browser.newContext({ viewport: { width: w, height: h } });
  const page = await browser2.newPage();
  await page.route("**/api/**", async (route) => {
    const url = route.request().url();
    const cors = { "access-control-allow-origin": "*", "content-type": "application/json" };
    const ok = (o) => route.fulfill({ status: 200, headers: cors, body: JSON.stringify(o) });
    if (url.includes("/api/health")) return ok({ ok: true, version: "probe" });
    if (url.endsWith("/api/sessions")) return ok({ sid: "probe", port: 0 });
    if (url.includes("/frames")) {
      const after = Number(new URL(url).searchParams.get("after") ?? "0");
      const all = [{ event: "route", race: "terran", commander: "raynor" }, { event: "ready" }, SHOP];
      if (after < all.length) return ok({ next: after + 1, frames: [all[after]] });
      await new Promise((r) => setTimeout(r, 1500));
      return ok({ next: after, frames: [] });
    }
    return ok({ ok: true });
  });
  await page.goto("http://127.0.0.1:8817/session/demo/shop?probe=1", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(3000);
  await page.screenshot({ path: ".shots/shop-align/final-shop-" + w + ".png" });
  await page.getByText("移除单位").first().click();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: ".shots/shop-align/final-dialog-" + w + ".png" });
  await browser2.close();
}
await browser.close();
console.log("shots done");
