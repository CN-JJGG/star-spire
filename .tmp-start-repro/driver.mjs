
import { chromium } from 'file:///D:/Code/Rust/HSCL/reference/战役与补丁/星际尖塔-开发/star-spire/apps/web/node_modules/playwright-core/index.mjs';
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.argv[2];
const BASE = process.argv[3] || 'http://127.0.0.1:8899';
const TAG = process.argv[4] || 'real';
fs.mkdirSync(OUT, { recursive: true });
const report = { tag: TAG, base: BASE, steps: [], console: [], pageErrors: [], network: [] };
const t0 = Date.now();
const log = (step, extra = {}) => { report.steps.push({ at: Date.now() - t0, step, ...extra }); };

const browser = await chromium.launch({ executablePath: process.env.CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 }, locale: 'zh-CN' });
const page = await ctx.newPage();

page.on('console', (m) => report.console.push({ type: m.type(), text: m.text().slice(0, 400) }));
page.on('pageerror', (e) => report.pageErrors.push(String(e && e.stack || e).slice(0, 800)));
page.on('requestfailed', (r) => report.network.push({ at: Date.now() - t0, failed: r.failure()?.errorText, url: r.url().slice(0, 200), method: r.method() }));
page.on('response', async (res) => {
  const u = res.url();
  if (!u.includes('/api/')) return;
  let body = '';
  try { body = (await res.text()).slice(0, 1200); } catch { body = '<unreadable>'; }
  report.network.push({ at: Date.now() - t0, status: res.status(), method: res.request().method(), url: u.replace(BASE, ''), body });
});

const shot = async (name) => { await page.screenshot({ path: path.join(OUT, TAG + '-' + name + '.png') }); };

await page.goto(BASE + '/setup', { waitUntil: 'networkidle' });
log('goto /setup', { url: page.url() });
await page.waitForTimeout(1500);
await shot('01-setup');

// list commander cards / buttons for evidence
const texts = await page.evaluate(() => Array.from(document.querySelectorAll('button')).map(b => (b.textContent || '').trim()).filter(Boolean));
log('buttons', { texts: texts.slice(0, 40) });

// pick 雷蒙德/雷诺 commander: try clicking a card containing 雷诺, else first card
const officerNames = ['雷诺', '凯瑞甘', '阿塔尼斯', '蒙斯克'];
let picked = null;
for (const n of officerNames) {
  const loc = page.locator('button, [role="button"], [data-officer]').filter({ hasText: n }).first();
  if (await loc.count()) { try { await loc.click({ timeout: 2000 }); picked = n; break; } catch {} }
}
log('picked-officer', { picked });
await page.waitForTimeout(800);
await shot('02-officer');

const startBtn = page.getByRole('button', { name: '开始游戏' });
const cnt = await startBtn.count();
log('start-button-count', { cnt, enabled: cnt ? await startBtn.first().isEnabled() : null });
if (cnt) {
  await startBtn.first().click();
  log('clicked 开始游戏');
  await page.waitForTimeout(600);
  await shot('03-busy');
  // wait for either navigation or notice
  try { await page.waitForURL(/\/session\//, { timeout: 30000 }); log('navigated', { url: page.url() }); }
  catch (e) { log('no-navigation', { url: page.url() }); }
  await page.waitForTimeout(1500);
  await shot('04-after-start');
}
log('after', { url: page.url() });
const noticeText = await page.evaluate(() => {
  const els = Array.from(document.querySelectorAll('[role="dialog"], [class*="notice"], [class*="Notice"], [class*="toast"]'));
  return els.map(e => (e.textContent || '').trim().slice(0, 500)).filter(Boolean).slice(0, 5);
});
log('dialogs', { noticeText });
await page.waitForTimeout(500);
await shot('05-final');
report.finalUrl = page.url();
fs.writeFileSync(path.join(OUT, TAG + '-report.json'), JSON.stringify(report, null, 2));
await browser.close();
console.log(JSON.stringify({ tag: TAG, finalUrl: report.finalUrl, steps: report.steps.slice(-6), api: report.network.map(n => n.method + ' ' + n.url + ' -> ' + (n.status ?? n.failed)), consoleErrors: report.console.filter(c => c.type === 'error').slice(0, 6), pageErrors: report.pageErrors.slice(0, 3) }, null, 1));
