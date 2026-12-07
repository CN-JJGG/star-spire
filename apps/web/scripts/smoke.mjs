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

await browser.close();

const failed = results.filter((r) => !r.ok);
for (const r of results) console.log((r.ok ? "PASS " : "FAIL ") + r.name.padEnd(28) + (r.detail ? " " + r.detail : ""));
console.log(`\n${results.length - failed.length}/${results.length} 通过`);
process.exit(failed.length === 0 ? 0 : 1);
