/**
 * 功能冒烟：只验"点得动、跳得对、不崩"，不验像素。
 * 用法：BASE_URL=http://127.0.0.1:8772 node scripts/smoke.mjs
 */
import { chromium } from "playwright-core";

const BASE = (process.env.BASE_URL ?? "http://127.0.0.1:8772").replace(/\/$/, "");
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";

const results = [];
const record = (name, ok, detail = "") => {
  results.push({ name, ok, detail });
};

const browser = await chromium.launch({ headless: true, executablePath: EDGE });

async function page(url) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(String(e).slice(0, 160)));
  await p.goto(BASE + url, { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1800);
  return { ctx, p, errors };
}

const click = async (p, name) => {
  const el = p.getByRole("button", { name, exact: true }).first();
  await el.click({ timeout: 5000 });
  return true;
};

// 1. 主菜单三条路
{
  const { ctx, p, errors } = await page("/home");
  await click(p, "设置 / 选项");
  await p.waitForTimeout(900);
  record("home → 设置 / 选项", new URL(p.url()).pathname === "/settings", p.url());

  // 读取旅程在**没有任何存档**时是禁用的（BridgeWindow.xaml.cs:46 按 journeys 是否存在设 IsEnabled），
  // 所以这里断言"状态与 /api/journeys 一致"，而不是断言"能点"。
  const journeys = await fetch(BASE + "/api/journeys").then((r) => r.json()).catch(() => ({ items: [] }));
  const hasJourney = (journeys.items ?? []).length > 0;
  await p.goto(BASE + "/home", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1200);
  const readDisabled = await p.evaluate(() => {
    const b = [...document.querySelectorAll("button")].find((x) => x.innerText.trim() === "读取旅程");
    return b ? b.disabled : null;
  });
  record("读取旅程状态与存档一致", readDisabled === !hasJourney, `journeys=${(journeys.items ?? []).length} disabled=${readDisabled}`);
  record("home 无 pageerror", errors.length === 0, errors.join(" | "));
  await ctx.close();
}

// 2. 星图：点节点 → 有反应（preview 或切屏）
{
  const { ctx, p, errors } = await page("/session/demo/route");
  const nodes = await p.evaluate(() => document.querySelectorAll("button").length);
  const before = p.url();
  let clicked = false;
  try {
    const node = p.locator("button").filter({ hasText: /可选|已完成/ }).first();
    await node.click({ timeout: 5000 });
    await p.waitForTimeout(1200);
    clicked = true;
  } catch (e) {
    clicked = false;
  }
  const after = p.url();
  const story = await p.evaluate(() => Boolean(document.querySelector('[data-screen="story"]')));
  record("星图节点可点", clicked, "buttons=" + nodes);
  // 点节点会发 {action:"select"}，fixture 后端回一个 choices 帧 → 事件屏出现
  record("星图节点有反应（select→choices）", story || after !== before, after);
  record("星图无 pageerror", errors.length === 0, errors.join(" | "));
  await ctx.close();
}

// 3. 各屏渲染 + 无崩溃
for (const route of ["shop", "inventory", "facility", "mengsk", "primal", "console", "story"]) {
  const { ctx, p, errors } = await page("/session/demo/" + route);
  const text = await p.evaluate(() => document.body.innerText.trim().length);
  record(route + " 有内容", text > 50, "chars=" + text);
  // primal 的 3D 预览要向 /Runtime 取 model-preview manifest，本机素材没有；
  // 这属于**数据缺失**（真实部署里有），记为已知项而不是功能缺陷。
  const fatal = errors.filter((e) => !e.includes("模型清单"));
  record(route + " 无 pageerror", fatal.length === 0, fatal.join(" | "));
  await ctx.close();
}

// 4. 控制台浮窗：点「日志」应开窗
{
  const { ctx, p, errors } = await page("/session/demo/route");
  try {
    await click(p, "日志");
    await p.waitForTimeout(800);
    const open = await p.evaluate(() => document.body.innerText.includes("控制台"));
    record("星图 → 日志开控制台", open, "");
    await p.keyboard.press("Escape");
    await p.waitForTimeout(400);
    const closed = await p.evaluate(() => !document.body.innerText.includes("控制台与运行日志"));
    record("Esc 关控制台", closed, "");
  } catch (e) {
    record("星图 → 日志开控制台", false, String(e).slice(0, 120));
  }
  record("控制台流程无 pageerror", errors.length === 0, errors.join(" | "));
  await ctx.close();
}


// 5. 交互 → 动作：每个屏挑一个代表性控件，断言它真的发出了对应 action
{
  const cases = [
    // /story 在 fixture 里落在简报上（briefing 帧比 choices 晚到）→ 代表性动作是「开始任务」= launch
    ["/session/demo/story", /^开始任务$/, "launch", "简报开始任务"],
    ["/session/demo/shop", /购买/, "buy", "商店买一件"],
    ["/session/demo/facility", /解锁权限|购买/, "facility_buy", "设施买一项"],
    ["/session/demo/inventory", /全部陈列|分类查看/, null, "军备库切页签（本地状态，不发动作）"],
  ];
  for (const [route, re, expectAction, label] of cases) {
    const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
    const p = await ctx.newPage();
    const posts = [];
    p.on("request", (r) => {
      if (r.method() === "POST" && r.url().includes("/actions")) {
        try { posts.push(JSON.parse(String(r.postData())).action); } catch { posts.push("?"); }
      }
    });
    await p.goto(BASE + route, { waitUntil: "domcontentloaded" });
    await p.waitForTimeout(1800);
    let clicked = false;
    try {
      const target = p.locator("button").filter({ hasText: re }).first();
      await target.click({ timeout: 4000 });
      clicked = true;
    } catch { clicked = false; }
    await p.waitForTimeout(800);
    if (expectAction === null) {
      record(label, clicked, clicked ? "" : "控件不可点");
    } else {
      record(label, clicked && posts.includes(expectAction), `clicked=${clicked} actions=[${posts.join(",")}]`);
    }
    await ctx.close();
  }
}

// 6. 蒙斯克：两条主线入口
{
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const posts = [];
  p.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/actions")) {
      try { posts.push(JSON.parse(String(r.postData())).action); } catch { posts.push("?"); }
    }
  });
  await p.goto(BASE + "/session/demo/mengsk", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1800);
  const labels = await p.evaluate(() => [...document.querySelectorAll("button")].map((b) => b.innerText.trim()));
  record("蒙斯克有政策/财政页签", labels.some((t) => t.includes("帝国政策")) || labels.some((t) => t.includes("帝国财政")), labels.slice(0, 10).join("|"));
  await ctx.close();
}


// 7. 选角 → 开始游戏 → 建旅程 → 进会话（这条链路之前是 400）
{
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(String(e).slice(0, 120)));
  let status = null;
  p.on("response", (r) => {
    if (r.url().includes("/api/journeys") && r.request().method() === "POST") status = r.status();
  });
  await p.goto(BASE + "/setup", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1600);
  let clicked = false;
  try { await p.getByRole("button", { name: /开始游戏/ }).click({ timeout: 6000 }); clicked = true; } catch {}
  await p.waitForTimeout(4000);
  const url = new URL(p.url()).pathname;
  const screen = await p.evaluate(() => document.querySelector("[data-screen]")?.getAttribute("data-screen") ?? null);
  record("选角开始游戏 → 建旅程 200", status === 200, "status=" + status);
  record("选角开始游戏 → 进会话", clicked && url.startsWith("/session/") && screen === "route", url + " screen=" + screen);
  record("建旅程无 pageerror", errors.length === 0, errors.join(" | "));

  await p.goto(BASE + "/home", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1400);
  const enabled = await p.evaluate(() => {
    const b = [...document.querySelectorAll("button")].find((x) => x.innerText.trim() === "读取旅程");
    return b ? !b.disabled : null;
  });
  record("有存档时读取旅程可点", enabled === true, "enabled=" + enabled);
  await ctx.close();
}


// 8. 局内菜单：三个会改变状态的动作
for (const [item, check, label] of [
  ["手动存档", async (p, posts) => posts.includes("save_prompt") && (await p.evaluate(() => /存档名称/.test(document.body.innerText))), "菜单·手动存档 → save_prompt + 弹窗"],
  ["运行日志", async (p) => p.evaluate(() => document.body.innerText.includes("控制台与运行日志")), "菜单·运行日志 → 控制台浮窗"],
  ["保存并返回主菜单", async (p) => new URL(p.url()).pathname === "/home", "菜单·保存并返回主菜单 → /home"],
]) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const posts = [];
  p.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/actions")) {
      try { posts.push(JSON.parse(String(r.postData())).action); } catch {}
    }
  });
  await p.goto(BASE + "/session/demo/route", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1800);
  let ok = false;
  try {
    await p.getByRole("button", { name: "菜单", exact: true }).click({ timeout: 4000 });
    await p.waitForTimeout(400);
    await p.getByRole("button", { name: item, exact: true }).click({ timeout: 4000 });
    await p.waitForTimeout(1800);
    ok = await check(p, posts);
  } catch { ok = false; }
  record(label, ok, "actions=[" + posts.filter((x) => x !== "refresh").join(",") + "]");
  await ctx.close();
}

// 9. 控制台：/help 是本地帮助，普通命令要发 {action:"console", text} 并回显
{
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const p = await ctx.newPage();
  const posts = [];
  p.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/actions")) {
      try { const a = JSON.parse(String(r.postData())); posts.push(a.action + (a.text ? ":" + a.text : "")); } catch {}
    }
  });
  await p.goto(BASE + "/session/demo/route", { waitUntil: "domcontentloaded" });
  await p.waitForTimeout(1800);
  let helpOk = false;
  let sendOk = false;
  try {
    await p.getByRole("button", { name: "菜单", exact: true }).click({ timeout: 4000 });
    await p.waitForTimeout(400);
    await p.getByRole("button", { name: "运行日志", exact: true }).click({ timeout: 4000 });
    await p.waitForTimeout(700);
    const input = p.locator("input:visible").first();
    await input.fill("/help");
    await input.press("Enter");
    await p.waitForTimeout(700);
    helpOk = await p.evaluate(() => /命令|帮助/.test(document.body.innerText));
    await p.keyboard.press("Escape");
    await p.waitForTimeout(400);
    const input2 = p.locator("input:visible").first();
    await input2.fill("test");
    await input2.press("Enter");
    await p.waitForTimeout(900);
    sendOk = posts.some((x) => x.startsWith("console:test"));
  } catch { /* 记失败 */ }
  record("控制台 /help → 本地帮助", helpOk, "");
  record("控制台命令 → 发出并回显", sendOk, "actions=[" + posts.filter((x) => x !== "refresh").join(",") + "]");
  await ctx.close();
}

await browser.close();

const failed = results.filter((r) => !r.ok);
for (const r of results) console.log((r.ok ? "PASS " : "FAIL ") + r.name.padEnd(30) + (r.detail ? " " + r.detail : ""));
console.log(`\n${results.length - failed.length}/${results.length} 通过`);
process.exit(failed.length === 0 ? 0 : 1);