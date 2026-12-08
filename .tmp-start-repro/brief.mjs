
import fs from 'node:fs'; import path from 'node:path';
const OUT = process.argv[2], BASE = process.argv[3], TAG = process.argv[4], PRESTEP = process.argv[5] || '';
const report = { tag: TAG, base: BASE, steps: [], frames: [], prestep: PRESTEP, console: [], pageErrors: [], network: [] };
const t0 = Date.now(); const log = (s, e = {}) => report.steps.push({ at: Date.now() - t0, s, ...e });
const browser = await (await import(process.env.PW)).chromium.launch({ executablePath: process.env.CHROME });
const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
page.on('console', m => report.console.push({ type: m.type(), text: m.text().slice(0, 300) }));
page.on('pageerror', e => report.pageErrors.push(String(e).slice(0, 400)));
page.on('response', async res => { const u = res.url(); if (!u.includes('/api/')) return;
  let b=''; try{ b=(await res.text()).slice(0,3000);}catch{}
  report.network.push({ at: Date.now()-t0, m: res.request().method(), u: u.replace(BASE,''), s: res.status(), b });
});
const shot = n => page.screenshot({ path: path.join(OUT, TAG + '-' + n + '.png') });
const body = () => page.evaluate(() => (document.body.innerText || '').slice(0, 1200));

const jr = await page.request.post(BASE + '/api/journeys', { data: { version: 1, mode: 'adventure', preset: 2, custom: null, commander: 'raynor', races: ['terran'], layers: '4', choices: '4', name: 'start-repro', player: 'Player', seed: '1' } });
const id = (await jr.json()).id; log('journey', { id, status: jr.status() });
await page.goto(BASE + '/session/' + encodeURIComponent(id) + '/route', { waitUntil: 'domcontentloaded' });
await page.waitForTimeout(3500);

// Prefer a combat node (战斗关卡) so 开始任务 is meaningful
const combat = page.locator('button[aria-label*="战斗关卡"]').first();
let nodeKind = 'combat';
if (await combat.count()) { await combat.click(); } else { nodeKind = 'other'; const n = page.locator('button[aria-label*="可选"]').first(); await n.click(); }
log('clicked node', { nodeKind });
await page.waitForTimeout(2500);
await shot('20-after-node');
log('after node body', { text: (await body()).slice(0, 700) });

const brief = page.locator('[data-story="briefing"]');
const hasBrief = await brief.count();
log('briefing present', { hasBrief });
if (hasBrief) {
  await shot('21-briefing');
  const launchBtn = page.getByRole('button', { name: '开始任务' });
  log('launch btn', { cnt: await launchBtn.count(), disabled: await launchBtn.count() ? await launchBtn.first().isDisabled() : null });
  if (await launchBtn.count()) {
    await launchBtn.first().click();
    log('clicked 开始任务');
    await page.waitForTimeout(500); await shot('22-launching');
    await page.waitForTimeout(7000); await shot('23-after-launch');
    log('after launch', { url: page.url(), text: (await body()).slice(0, 900) });
  }
} else {
  // brief via preview node
  await shot('21-no-briefing');
}
fs.writeFileSync(path.join(OUT, TAG + '-brief.json'), JSON.stringify(report, null, 2));
await browser.close();
const frames = report.network.filter(n => n.u.includes('/frames')).map(n => n.b).join(' ');
console.log(JSON.stringify({ tag: TAG, steps: report.steps, actions: report.network.filter(n=>n.u.includes('/actions')).map(n=>[n.m,n.u,n.s,n.b]), frameEvents: [...frames.matchAll(/"event":"([a-z_]+)"/g)].map(m=>m[1]).slice(0,40), errors: report.console.filter(c=>c.type==='error').slice(0,5), pageErrors: report.pageErrors.slice(0,3) }, null, 1).slice(0, 6000));
