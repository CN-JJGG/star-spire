
import fs from 'node:fs';
import path from 'node:path';
const OUT = process.argv[2], BASE = process.argv[3], TAG = process.argv[4];
const report = { tag: TAG, base: BASE, steps: [], console: [], pageErrors: [], network: [] };
const t0 = Date.now(); const log = (s, e = {}) => report.steps.push({ at: Date.now() - t0, s, ...e });
const browser = await (await import(process.env.PW)).chromium.launch({ executablePath: process.env.CHROME });
const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
page.on('console', m => report.console.push({ type: m.type(), text: m.text().slice(0, 300) }));
page.on('pageerror', e => report.pageErrors.push(String(e).slice(0, 400)));
page.on('response', async res => { if (!res.url().includes('/api/') || res.url().includes('/frames')) return; let b=''; try{ b=(await res.text()).slice(0,400);}catch{} report.network.push({ at: Date.now()-t0, m: res.request().method(), u: res.url().replace(BASE,''), s: res.status(), b }); });
const shot = n => page.screenshot({ path: path.join(OUT, TAG + '-' + n + '.png') });
const body = () => page.evaluate(() => (document.body.innerText || '').slice(0, 1500));

// 1. create journey through the API exactly as the UI does
const req = { version: 1, mode: 'adventure', preset: 2, custom: null, commander: 'raynor', races: ['terran'], layers: '4', choices: '4', name: 'start-repro', player: 'Player', seed: '' };
const jr = await page.request.post(BASE + '/api/journeys', { data: req });
report.network.push({ at: Date.now()-t0, m: 'POST', u: '/api/journeys (api user)', s: jr.status(), b: (await jr.text()).slice(0,400) });
log('createJourney', { status: jr.status() });
if (jr.status() !== 200) { await page.goto(BASE + '/setup'); await shot('01-setup'); fs.writeFileSync(path.join(OUT, TAG+'-chain.json'), JSON.stringify(report,null,2)); await browser.close(); console.log(JSON.stringify(report, null, 1)); process.exit(0); }
const id = (await jr.json()).id;

await page.goto(BASE + '/session/' + encodeURIComponent(id) + '/route', { waitUntil: 'domcontentloaded' });
log('goto route', { id, url: page.url() });
await page.waitForTimeout(3000);
await shot('10-route');
log('route body', { text: (await body()).slice(0, 800) });
const clickables = await page.evaluate(() => Array.from(document.querySelectorAll('[role="button"], button, svg [data-node], [class*="node"], [class*="Node"]')).map(e => ({ tag: e.tagName, cls: (e.getAttribute('class')||'').slice(0,60), txt: (e.textContent||'').trim().slice(0,40), aria: e.getAttribute('aria-label') })).slice(0, 30));
log('route clickables', { clickables });

// try to pick a selectable node
const node = page.locator('[class*="node" i][class*="select" i], [data-selectable], [aria-label*="关卡"], [aria-label*="节点"], [class*="Node"][class*="avail" i]').first();
let clickedNode = null;
if (await node.count()) { try { await node.click({ timeout: 3000 }); clickedNode = true; } catch {} }
if (!clickedNode) {
  // fall back: click each clickable and see if a brief appears
  const cands = page.locator('[class*="node" i]');
  const n = await cands.count();
  log('node candidates', { n });
  for (let i = 0; i < Math.min(n, 12); i++) {
    try { await cands.nth(i).click({ timeout: 1500 }); } catch { continue; }
    await page.waitForTimeout(500);
    const t = await body();
    if (/简报|开始任务|关卡|BRIEF/i.test(t) && t.length > 60) { clickedNode = i; break; }
  }
}
log('node click', { clickedNode });
await page.waitForTimeout(1500);
await shot('11-brief');
const brief = await body();
log('brief body', { text: brief.slice(0, 1200) });
const btns = await page.evaluate(() => Array.from(document.querySelectorAll('button, [role="button"]')).map(b => (b.textContent || '').trim()).filter(Boolean).slice(0, 40));
log('buttons after node', { btns });
const launch = page.getByRole('button', { name: /开始任务|开始战斗|出发/ });
if (await launch.count()) {
  await launch.first().click();
  log('clicked 开始任务');
  await page.waitForTimeout(600);
  await shot('12-launching');
  await page.waitForTimeout(6000);
  await shot('13-after-launch');
  log('after launch', { url: page.url(), text: (await body()).slice(0, 900) });
} else { log('no launch button'); }
fs.writeFileSync(path.join(OUT, TAG + '-chain.json'), JSON.stringify(report, null, 2));
await browser.close();
console.log(JSON.stringify({ tag: TAG, steps: report.steps, api: report.network, pageErrors: report.pageErrors.slice(0,3), consoleErrors: report.console.filter(c => c.type === 'error').slice(0,5) }, null, 1).slice(0, 9000));
