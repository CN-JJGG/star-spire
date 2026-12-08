
import fs from 'node:fs'; import path from 'node:path';
const OUT = process.argv[2], BASE = process.argv[3], TAG = process.argv[4];
const report = { tag: TAG, base: BASE, events: [], steps: [], console: [], pageErrors: [] };
const t0 = Date.now();
const browser = await (await import(process.env.PW)).chromium.launch({ executablePath: process.env.CHROME });
const page = await (await browser.newContext({ viewport: { width: 1600, height: 900 } })).newPage();
page.on('console', m => report.console.push({ type: m.type(), text: m.text().slice(0, 200) }));
page.on('pageerror', e => report.pageErrors.push(String(e).slice(0, 300)));
page.on('response', async res => { const u = res.url(); if (!u.includes('/frames')) return;
  try { const j = await res.json(); for (const f of j.frames || []) report.events.push({ at: Date.now()-t0, event: f.event, accepted: f.accepted, preview: f.preview }); } catch {} });
const jr = await page.request.post(BASE + '/api/journeys', { data: { version: 1, mode: 'adventure', preset: 2, custom: null, commander: 'raynor', races: ['terran'], layers: '4', choices: '4', name: 'replay-watch', player: 'Player', seed: '' } });
const id = (await jr.json()).id;
await page.goto(BASE + '/session/' + encodeURIComponent(id) + '/route', { waitUntil: 'domcontentloaded' });
for (let i = 0; i < 10; i++) {
  await page.waitForTimeout(4000);
  const snap = await page.evaluate(() => ({
    brief: !!document.querySelector('[data-story="briefing"]'),
    startBtn: Array.from(document.querySelectorAll('button')).some(b => (b.textContent||'').trim() === '开始任务'),
    text: (document.body.innerText || '').slice(0, 200).replace(/\n/g, ' | '),
  }));
  report.steps.push({ at: Date.now()-t0, i, ...snap });
  await page.screenshot({ path: path.join(OUT, TAG + '-t' + i + '.png') });
}
fs.writeFileSync(path.join(OUT, TAG + '-replay.json'), JSON.stringify(report, null, 2));
await browser.close();
console.log(JSON.stringify({ events: report.events, steps: report.steps.map(s => ({ t: s.at, i: s.i, brief: s.brief, startBtn: s.startBtn, text: s.text.slice(0, 90) })), pageErrors: report.pageErrors.slice(0,3) }, null, 1).slice(0, 5000));
