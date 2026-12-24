(() => {
  const DATA = window.__WIKI_DATA__ || {
    generatedAt: '',
    counts: {},
    commanders: [],
    units: [],
    techs: [],
    relics: [],
    supports: [],
    blessings: [],
    mutations: [],
    bossFactors: [],
    events: [],
    mechanics: [],
  };

  // In a portable ZIP the server handles the original URLs. A local file has no HTTP router.
  const assetPath = src => location.protocol === 'file:'
    ? window.__WIKI_ASSET_ALIASES__?.[src] ?? src
    : src;

  const state = {
    route: 'home',
    query: '',
    commanderId: DATA.commanders[0]?.id || 'raynor',
    filters: {
      unitRace: '全部',
      unitSub: '全部',
      techRace: '全部',
      techCat: '全部',
      techQuality: 0,
      relicQuality: 0,
      supportQuality: 0,
      effectTab: 'blessings',
      eventFilter: '全部',
    },
    pageLimit: 60,
  };

  const NAV = [
    { id: 'home', label: '总览首页', count: null },
    { id: 'commanders', label: '指挥官百科', count: DATA.commanders.length },
    { id: 'units', label: '单位与建筑', count: DATA.units.length },
    { id: 'tech', label: '科技与升级', count: DATA.techs.length },
    { id: 'relics', label: '遗物图鉴', count: DATA.relics.length },
    { id: 'supports', label: '支援栏道具', count: DATA.supports.length },
    { id: 'effects', label: '祝福 · 突变 · Boss', count: DATA.blessings.length + DATA.mutations.length + DATA.bossFactors.length },
    { id: 'events', label: '随机事件', count: DATA.events.length },
    { id: 'mechanics', label: '核心机制', count: DATA.mechanics.length },
  ];

  const unitById = new Map(DATA.units.map(u => [u.id, u]));
  const unitByName = new Map(DATA.units.map(u => [u.name, u]));
  const techById = new Map(DATA.techs.map(t => [t.id, t]));

  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function iconHtml(src, fallbackText = '★') {
    if (src) {
      return `<div class="icon-frame"><img src="${esc(assetPath(src))}" alt="" loading="lazy" onerror="this.remove();" /></div>`;
    }
    return `<div class="icon-frame"><span class="icon-fallback">${esc(fallbackText.slice(0, 1))}</span></div>`;
  }

  function renderUnitText(u, compact = false) {
    if (u.intro && u.role) {
      return `
        <div class="unit-intro">${esc(u.intro)}</div>
        ${!compact && u.quip ? `<div class="unit-quip">${esc(u.quip)}</div>` : ''}
        <div class="unit-role"><span>定位：</span>${esc(u.role)}</div>
      `;
    }
    const raw = u.description || u.detail || '';
    const lines = raw.split('\n').map(l => l.trim()).filter(Boolean);
    const roleIdx = lines.findIndex(l => l.startsWith('定位：'));
    if (roleIdx > 0) {
      const head = lines.slice(0, roleIdx);
      const hasQuote = head.length >= 2 && head[head.length - 1].startsWith('“');
      const intro = (hasQuote ? head.slice(0, -1) : head).join('\n');
      const quip = hasQuote ? head[head.length - 1] : '';
      const role = lines[roleIdx].slice(3).trim();
      const extra = lines.slice(roleIdx + 1).join('\n');
      return `
        <div class="unit-intro">${esc(intro)}</div>
        ${!compact && quip ? `<div class="unit-quip">${esc(quip)}</div>` : ''}
        <div class="unit-role"><span>定位：</span>${esc(role)}</div>
        ${!compact && extra ? `<div class="plain-desc" style="margin-top:4px;">${esc(extra)}</div>` : ''}
      `;
    }
    return `<div class="plain-desc">${esc(raw)}</div>`;
  }

  function renderNav() {
    $('brandMeta').textContent = DATA.generatedAt ? `数据同步：${DATA.generatedAt}` : '星际尖塔资料库';
    $('topbarMeta').textContent = `收录 ${DATA.units.length} 单位 · ${DATA.techs.length} 科技 · ${DATA.relics.length} 遗物 · ${DATA.supports.length} 支援`;
    $('navList').innerHTML = NAV.map(n => `
      <button class="nav-item ${state.route === n.id ? 'active' : ''}" data-route="${n.id}">
        <span>${esc(n.label)}</span>
        ${n.count !== null ? `<span class="nav-badge">${n.count}</span>` : ''}
      </button>
    `).join('');
  }

  function setRoute(route, resetLimit = true) {
    state.route = NAV.some(n => n.id === route) ? route : 'home';
    if (resetLimit) state.pageLimit = 60;
    if (location.hash !== '#' + state.route) {
      history.replaceState(null, '', '#' + state.route);
    }
    $('sidebar').classList.remove('open');
    renderNav();
    renderMain();
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  function openDrawer(title, html) {
    $('drawerTitle').textContent = title;
    $('drawerBody').innerHTML = html;
    $('drawerBackdrop').classList.add('open');
  }
  function closeDrawer() {
    $('drawerBackdrop').classList.remove('open');
  }

  function openUnitDrawer(u) {
    const techsHtml = (u.relatedTechs && u.relatedTechs.length)
      ? `<div class="sub-heading">关联专属科技 (${u.relatedTechs.length})</div>
         <div class="drawer-link-list">
           ${u.relatedTechs.map(rt => {
             const fullT = techById.get(rt.id);
             return `<button class="drawer-link" data-open-tech="${esc(rt.id)}">
               ${rt.icon ? `<img src="${esc(assetPath(rt.icon))}" alt="" />` : ''}
               <div>
                 <div style="font-weight:700;color:#fff;">${esc(rt.name)}</div>
                 <div style="font-size:12px;color:var(--text-sub);margin-top:2px;">${esc((fullT?.description || '').slice(0, 72))}${(fullT?.description || '').length > 72 ? '…' : ''}</div>
               </div>
             </button>`;
           }).join('')}
         </div>`
      : `<div style="margin-top:16px;color:var(--text-muted);font-size:13px;">暂无单独绑定的专属科技条目。</div>`;

    openDrawer(u.name, `
      <div class="card-top q-${u.quality || 1}" style="margin-bottom:14px;">
        ${iconHtml(u.icon, u.name)}
        <div class="card-head">
          <div class="card-title-row">
            <span class="card-title" style="font-size:19px;">${esc(u.name)}</span>
            <span class="tag tag-race-${esc(u.race || '通用')}">${esc(u.race || '通用')}</span>
            <span class="tag tag-q">${esc(u.qualityName || '普通')}</span>
            ${u.price ? `<span class="tag tag-price">${u.price} 军费</span>` : ''}
          </div>
          <div class="card-meta">${esc(u.subfaction || '')} · <code>${esc(u.en || u.id || '')}</code></div>
        </div>
      </div>
      <div style="padding:14px 16px;border-radius:10px;background:rgba(15,28,48,0.8);border:1px solid var(--border);">
        ${renderUnitText(u, false)}
      </div>
      ${techsHtml}
    `);
  }

  function openTechDrawer(t) {
    const unitsHtml = (t.units && t.units.length)
      ? `<div class="sub-heading">所属单位</div>
         <div class="drawer-link-list">
           ${t.units.map(uid => {
             const u = unitById.get(uid);
             if (!u) return '';
             return `<button class="drawer-link" data-open-unit="${esc(u.id)}">
               ${u.icon ? `<img src="${esc(assetPath(u.icon))}" alt="" />` : ''}
               <div>
                 <div style="font-weight:700;color:#fff;">${esc(u.name)}</div>
                 <div style="font-size:12px;color:var(--text-sub);">${esc(u.role || u.subfaction)}</div>
               </div>
             </button>`;
           }).join('')}
         </div>`
      : '';

    openDrawer(t.name, `
      <div class="card-top q-${t.quality || 1}" style="margin-bottom:14px;">
        ${iconHtml(t.icon, t.name)}
        <div class="card-head">
          <div class="card-title-row">
            <span class="card-title" style="font-size:18px;">${esc(t.name)}</span>
            <span class="tag tag-race-${esc(t.race || '通用')}">${esc(t.race || '通用')}</span>
            <span class="tag tag-q">${esc(t.qualityName || '普通')}</span>
            ${t.price ? `<span class="tag tag-price">${t.price} 军费</span>` : ''}
          </div>
          <div class="card-meta">${esc(t.category || '')} · <code>${esc(t.en || t.id)}</code></div>
        </div>
      </div>
      <div class="plain-desc" style="padding:14px 16px;border-radius:10px;background:rgba(15,28,48,0.8);border:1px solid var(--border);">${esc(t.description)}</div>
      ${unitsHtml}
    `);
  }

  function openGenericDrawer(item, subtitle) {
    openDrawer(item.name, `
      <div class="card-top q-${item.quality || item.severity || 1}" style="margin-bottom:14px;">
        ${iconHtml(item.icon, item.name)}
        <div class="card-head">
          <div class="card-title-row">
            <span class="card-title" style="font-size:18px;">${esc(item.name)}</span>
            ${item.qualityName ? `<span class="tag tag-q">${esc(item.qualityName)}</span>` : ''}
            ${item.price ? `<span class="tag tag-price">${item.price} 军费</span>` : ''}
          </div>
          <div class="card-meta">${esc(subtitle || item.tag || item.id || '')}</div>
        </div>
      </div>
      <div class="plain-desc" style="padding:14px 16px;border-radius:10px;background:rgba(15,28,48,0.8);border:1px solid var(--border);">${esc(item.description || item.detail || '')}</div>
    `);
  }

  function renderSearchResults(q) {
    const low = q.toLowerCase();
    const match = (...fields) => fields.some(f => String(f || '').toLowerCase().includes(low));

    const uHits = DATA.units.filter(u => match(u.name, u.en, u.intro, u.quip, u.role, u.subfaction)).slice(0, 24);
    const tHits = DATA.techs.filter(t => match(t.name, t.en, t.description, t.category)).slice(0, 24);
    const rHits = DATA.relics.filter(r => match(r.name, r.description, r.tag)).slice(0, 20);
    const sHits = DATA.supports.filter(s => match(s.name, s.description, s.tag)).slice(0, 20);
    const eHits = [...DATA.blessings, ...DATA.mutations, ...DATA.bossFactors].filter(x => match(x.name, x.description)).slice(0, 20);
    const evHits = DATA.events.filter(x => match(x.name, x.body)).slice(0, 12);

    const total = uHits.length + tHits.length + rHits.length + sHits.length + eHits.length + evHits.length;
    if (!total) {
      return `<div class="section-head"><h2 class="section-title">全局搜索：“${esc(q)}”</h2></div>
              <div class="empty-state">未找到匹配条目，试试换个关键词（如“雷神”“兴奋剂”“悬赏”“护盾”）。</div>`;
    }

    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">全局搜索：“${esc(q)}”</h2>
          <p class="section-desc">实时跨分类检索结果（点击任意卡片查看详情）</p>
        </div>
      </div>
      ${uHits.length ? `<div class="sub-heading">单位与建筑 (${uHits.length})</div><div class="card-grid">${uHits.map(unitCardHtml).join('')}</div>` : ''}
      ${tHits.length ? `<div class="sub-heading">科技与升级 (${tHits.length})</div><div class="card-grid">${tHits.map(techCardHtml).join('')}</div>` : ''}
      ${rHits.length ? `<div class="sub-heading">遗物 (${rHits.length})</div><div class="card-grid compact">${rHits.map(r => gearCardHtml(r, 'relic')).join('')}</div>` : ''}
      ${sHits.length ? `<div class="sub-heading">支援栏道具 (${sHits.length})</div><div class="card-grid compact">${sHits.map(x => gearCardHtml(x, 'support')).join('')}</div>` : ''}
      ${eHits.length ? `<div class="sub-heading">祝福 / 突变 / Boss 因子 (${eHits.length})</div><div class="card-grid compact">${eHits.map(effectCardHtml).join('')}</div>` : ''}
      ${evHits.length ? `<div class="sub-heading">随机事件 (${evHits.length})</div><div class="card-grid">${evHits.map(eventCardHtml).join('')}</div>` : ''}
    `;
  }

  function unitCardHtml(u) {
    const chips = (u.relatedTechs || []).slice(0, 4).map(t => `<span class="tech-chip">${esc(t.name)}</span>`).join('');
    const more = (u.relatedTechs || []).length > 4 ? `<span class="tech-chip">+${u.relatedTechs.length - 4}</span>` : '';
    return `
      <article class="item-card q-${u.quality}" data-open-unit="${esc(u.id)}">
        <div class="card-top">
          ${iconHtml(u.icon, u.name)}
          <div class="card-head">
            <div class="card-title-row">
              <span class="card-title">${esc(u.name)}</span>
              <span class="tag tag-race-${esc(u.race)}">${esc(u.race)}</span>
              <span class="tag tag-q">${esc(u.qualityName)}</span>
              ${u.price ? `<span class="tag tag-price">${u.price} 军费</span>` : ''}
            </div>
            <div class="card-meta">${esc(u.subfaction)}</div>
          </div>
        </div>
        <div>${renderUnitText(u, false)}</div>
        ${chips ? `<div class="tech-chips">${chips}${more}</div>` : ''}
      </article>
    `;
  }

  function techCardHtml(t) {
    return `
      <article class="item-card q-${t.quality}" data-open-tech="${esc(t.id)}">
        <div class="card-top">
          ${iconHtml(t.icon, t.name)}
          <div class="card-head">
            <div class="card-title-row">
              <span class="card-title">${esc(t.name)}</span>
              <span class="tag tag-race-${esc(t.race)}">${esc(t.race)}</span>
              <span class="tag tag-q">${esc(t.qualityName)}</span>
              ${t.price ? `<span class="tag tag-price">${t.price} 军费</span>` : ''}
            </div>
            <div class="card-meta">${esc(t.category)}</div>
          </div>
        </div>
        <div class="plain-desc">${esc(t.description)}</div>
      </article>
    `;
  }

  function gearCardHtml(item, kind) {
    return `
      <article class="item-card q-${item.quality}" data-open-gear="${kind}:${esc(item.id)}">
        <div class="card-top">
          ${iconHtml(item.icon, item.name)}
          <div class="card-head">
            <div class="card-title-row">
              <span class="card-title">${esc(item.name)}</span>
              <span class="tag tag-q">${esc(item.qualityName)}</span>
              ${item.price ? `<span class="tag tag-price">${item.price} 军费</span>` : ''}
            </div>
            <div class="card-meta">${esc(item.tag)}</div>
          </div>
        </div>
        <div class="plain-desc">${esc(item.description)}</div>
      </article>
    `;
  }

  function effectCardHtml(x) {
    return `
      <article class="item-card q-${Math.min(5, Math.max(1, x.severity || 1))}" data-open-effect="${esc(x.id)}">
        <div class="card-top">
          ${iconHtml(x.icon, x.name)}
          <div class="card-head">
            <div class="card-title-row">
              <span class="card-title">${esc(x.name)}</span>
              <span class="tag tag-q">${esc(x.qualityName)}</span>
            </div>
          </div>
        </div>
        <div class="plain-desc">${esc(x.description || '无额外说明')}</div>
      </article>
    `;
  }

  function eventCardHtml(ev) {
    const actsText = ev.acts?.length ? `第 ${ev.acts.join('/')} 幕` : '';
    const cmdText = ev.commanders?.length ? `${ev.commanders.join('/')} 专属` : '';
    return `
      <article class="event-card" data-open-event="${esc(ev.id)}">
        <div class="event-banner">
          ${ev.art ? `<img src="${esc(assetPath(ev.art))}" alt="" loading="lazy" onerror="this.remove();" />` : ''}
          <div class="event-banner-overlay">
            <h3 class="event-banner-title">${esc(ev.name)}</h3>
            <span class="tag tag-ev-${esc(ev.type || 'neutral')}">${esc(ev.typeLabel || '随机事件')}</span>
          </div>
        </div>
        <div class="event-body">
          <div class="card-title-row">
            ${actsText ? `<span class="tag">${esc(actsText)}</span>` : ''}
            ${cmdText ? `<span class="tag tag-price">${esc(cmdText)}</span>` : ''}
            <span class="tag">${(ev.options || []).length} 个选项</span>
          </div>
          <div class="event-excerpt">${esc(ev.body)}</div>
          ${ev.options?.length ? `
            <div class="event-choice-pills">
              ${ev.options.slice(0, 4).map(o => `<span class="event-choice-pill">▸ ${esc(o.label)}</span>`).join('')}
            </div>` : ''}
        </div>
      </article>
    `;
  }

  function openEventDrawer(ev) {
    const actsText = ev.acts?.length ? `出现幕数：第 ${ev.acts.join(' / ')} 幕` : '';
    const cmdText = ev.commanders?.length ? `限定指挥官：${ev.commanders.join(' / ')}` : '全指挥官通用';
    openDrawer(ev.name, `
      ${ev.art ? `<img class="drawer-event-art" src="${esc(assetPath(ev.art))}" alt="" onerror="this.remove();" />` : ''}
      <div class="card-title-row" style="margin-bottom:12px;">
        <span class="tag tag-ev-${esc(ev.type || 'neutral')}">${esc(ev.typeLabel || '随机事件')}</span>
        ${actsText ? `<span class="tag">${esc(actsText)}</span>` : ''}
        <span class="tag tag-price">${esc(cmdText)}</span>
      </div>
      <div class="plain-desc" style="padding:14px 16px;border-radius:10px;background:rgba(15,28,48,0.82);border:1px solid var(--border);margin-bottom:16px;">${esc(ev.body)}</div>
      <div class="sub-heading">事件选项与结局 (${(ev.options || []).length})</div>
      <div class="event-opts">
        ${(ev.options || []).map(o => `
          <div class="event-opt" style="padding:11px 12px;">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <strong style="font-size:14px;">▸ ${esc(o.label)}</strong>
              ${(o.hints || []).map(h => `<span class="tag">${esc(h)}</span>`).join('')}
            </div>
            ${o.outcome ? `<div class="drawer-outcome">${esc(o.outcome)}</div>` : ''}
          </div>
        `).join('')}
      </div>
    `);
  }

  function renderHome() {
    const c = DATA.counts || {};
    return `
      <section class="hero">
        <h1>星际尖塔 · 战术资料库</h1>
        <p>完整收录当前版本 6 位指挥官、${c.units || 0} 个可用单位与建筑、${c.techs || 0} 项科技升级、${c.relics || 0} 件遗物、${c.supports || 0} 件 6 格支援栏道具，以及全部祝福、突变词条、Boss 因子与星图事件。全部数据直接从最新启动器运行时自动同步。</p>
      </section>

      <div class="stat-grid">
        <div class="stat-card" data-jump="commanders"><div class="stat-num">${c.commanders || 6}</div><div class="stat-label">可选指挥官</div></div>
        <div class="stat-card" data-jump="units"><div class="stat-num">${c.units || 0}</div><div class="stat-label">单位与建筑图鉴</div></div>
        <div class="stat-card" data-jump="tech"><div class="stat-num">${c.techs || 0}</div><div class="stat-label">科技与专属升级</div></div>
        <div class="stat-card" data-jump="relics"><div class="stat-num">${c.relics || 0}</div><div class="stat-label">冒险遗物</div></div>
        <div class="stat-card" data-jump="supports"><div class="stat-num">${c.supports || 0}</div><div class="stat-label">局内支援道具</div></div>
        <div class="stat-card" data-jump="effects"><div class="stat-num">${(c.blessings || 0) + (c.mutations || 0) + (c.bossFactors || 0)}</div><div class="stat-label">祝福 / 突变 / Boss</div></div>
        <div class="stat-card" data-jump="events"><div class="stat-num">${c.events || 0}</div><div class="stat-label">星图随机事件</div></div>
      </div>

      <div class="sub-heading">六大指挥官速览</div>
      <div class="card-grid compact">
        ${DATA.commanders.map(cmd => `
          <article class="item-card q-3" data-jump-cmd="${esc(cmd.id)}">
            <div class="card-top">
              ${iconHtml(cmd.relicIcon, cmd.name)}
              <div class="card-head">
                <div class="card-title-row">
                  <span class="card-title">${esc(cmd.name)}</span>
                  <span class="tag tag-race-${esc(cmd.race)}">${esc(cmd.race)}</span>
                </div>
                <div class="card-meta">${esc(cmd.facility || cmd.title)}</div>
              </div>
            </div>
            <div class="plain-desc">${esc(cmd.description)}</div>
          </article>
        `).join('')}
      </div>
    `;
  }

  function renderCommanders() {
    const cmd = DATA.commanders.find(c => c.id === state.commanderId) || DATA.commanders[0];
    if (!cmd) return '<div class="empty-state">暂无指挥官数据</div>';

    const renderPool = (list) => (list || []).map(row => {
      const matched = unitByName.get(row.name);
      return `
        <article class="item-card q-${matched?.quality || 2}" ${matched ? `data-open-unit="${esc(matched.id)}"` : `data-open-lobby="${esc(cmd.id)}:${esc(row.name)}"`}>
          <div class="card-top">
            ${iconHtml(row.icon || matched?.icon, row.name)}
            <div class="card-head">
              <div class="card-title-row">
                <span class="card-title">${esc(row.name)}</span>
                ${row.group ? `<span class="tag">${esc(row.group)}</span>` : ''}
              </div>
            </div>
          </div>
          <div>${renderUnitText(matched || row, false)}</div>
        </article>
      `;
    }).join('');

    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">指挥官百科</h2>
          <p class="section-desc">查看六位指挥官的初始遗物、专属设施机制、初始部队与完整招募单位池</p>
        </div>
      </div>
      <div class="cmd-tabs">
        ${DATA.commanders.map(c => `
          <button class="cmd-tab ${c.id === cmd.id ? 'active' : ''}" data-cmd="${esc(c.id)}">
            ${c.relicIcon ? `<img src="${esc(assetPath(c.relicIcon))}" alt="" />` : ''}
            <span>${esc(c.name)}</span>
            <span class="tag tag-race-${esc(c.race)}">${esc(c.race)}</span>
          </button>
        `).join('')}
      </div>

      <section class="cmd-hero">
        <div class="cmd-hero-top">
          ${iconHtml(cmd.relicIcon, cmd.name)}
          <div>
            <h2>${esc(cmd.name)} · <span style="color:var(--accent);font-size:17px;">${esc(cmd.title)}</span></h2>
            <div style="color:var(--gold);font-size:13px;margin-top:3px;">初始遗物：${esc(cmd.relic)}　|　专属设施：${esc(cmd.facility)}</div>
          </div>
        </div>
        <div class="plain-desc">${esc(cmd.description)}</div>
        ${cmd.mechanic ? `<div style="margin-top:8px;font-size:13px;color:var(--accent);">招募规则：${esc(cmd.mechanic)}</div>` : ''}
        ${cmd.highlights?.length ? `<ul class="cmd-points">${cmd.highlights.map(h => `<li>${esc(h)}</li>`).join('')}</ul>` : ''}
      </section>

      ${cmd.startingUnits?.length ? `<div class="sub-heading">初始单位 (${cmd.startingUnits.length})</div><div class="card-grid compact">${renderPool(cmd.startingUnits)}</div>` : ''}
      ${cmd.defenses?.length ? `<div class="sub-heading">初始防御建筑 (${cmd.defenses.length})</div><div class="card-grid compact">${renderPool(cmd.defenses)}</div>` : ''}
      ${cmd.units?.length ? `<div class="sub-heading">完整可招募单位池 (${cmd.units.length})</div><div class="card-grid compact">${renderPool(cmd.units)}</div>` : ''}
    `;
  }

  function renderUnits() {
    const races = ['全部', '人类', '异虫', '星灵'];
    const subs = ['全部', ...Array.from(new Set(DATA.units
      .filter(u => state.filters.unitRace === '全部' || u.race === state.filters.unitRace)
      .map(u => u.subfaction)))];

    if (!subs.includes(state.filters.unitSub)) state.filters.unitSub = '全部';

    const list = DATA.units.filter(u =>
      (state.filters.unitRace === '全部' || u.race === state.filters.unitRace) &&
      (state.filters.unitSub === '全部' || u.subfaction === state.filters.unitSub)
    );
    const shown = list.slice(0, state.pageLimit);

    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">单位与建筑图鉴</h2>
          <p class="section-desc">共 ${list.length} 个条目 · 点击卡片可查看全部关联专属科技并双向跳转</p>
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">种族：</span>
          ${races.map(r => `<button class="pill ${state.filters.unitRace === r ? 'active' : ''}" data-race="${r}" data-f-unit-race="${r}">${r}</button>`).join('')}
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">派系：</span>
          ${subs.map(s => `<button class="pill ${state.filters.unitSub === s ? 'active' : ''}" data-f-unit-sub="${esc(s)}">${esc(s)}</button>`).join('')}
        </div>
      </div>
      <div class="card-grid">${shown.map(unitCardHtml).join('')}</div>
      ${list.length > shown.length ? `<div class="load-more-wrap"><button class="btn-primary" id="loadMoreBtn">加载更多（剩余 ${list.length - shown.length} 条）</button></div>` : ''}
    `;
  }

  function renderTech() {
    const races = ['全部', '人类', '异虫', '星灵', '通用'];
    const cats = ['全部', ...Array.from(new Set(DATA.techs.map(t => t.category)))];
    const quals = [[0, '全部品质'], [1, '普通'], [2, '精良'], [3, '稀有'], [4, '史诗'], [5, '传说']];

    const list = DATA.techs.filter(t =>
      (state.filters.techRace === '全部' || t.race === state.filters.techRace) &&
      (state.filters.techCat === '全部' || t.category === state.filters.techCat) &&
      (state.filters.techQuality === 0 || t.quality === state.filters.techQuality)
    );
    const shown = list.slice(0, state.pageLimit);

    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">科技与升级图鉴</h2>
          <p class="section-desc">共 ${list.length} 项科技 · 涵盖常规科技、渐进式科技与指挥官/扩展专属升级</p>
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">种族：</span>
          ${races.map(r => `<button class="pill ${state.filters.techRace === r ? 'active' : ''}" data-race="${r}" data-f-tech-race="${r}">${r}</button>`).join('')}
        </div>
        <div class="filter-group">
          <span class="filter-label">品质：</span>
          ${quals.map(([q, lbl]) => `<button class="pill ${state.filters.techQuality === q ? 'active' : ''}" data-f-tech-q="${q}">${lbl}</button>`).join('')}
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">分类：</span>
          ${cats.map(c => `<button class="pill ${state.filters.techCat === c ? 'active' : ''}" data-f-tech-cat="${esc(c)}">${esc(c)}</button>`).join('')}
        </div>
      </div>
      <div class="card-grid">${shown.map(techCardHtml).join('')}</div>
      ${list.length > shown.length ? `<div class="load-more-wrap"><button class="btn-primary" id="loadMoreBtn">加载更多（剩余 ${list.length - shown.length} 条）</button></div>` : ''}
    `;
  }

  function renderGearList(kind, title, desc, items, qKey) {
    const quals = [[0, '全部品质'], [1, '普通'], [2, '精良'], [3, '稀有'], [4, '史诗'], [5, '传说']];
    const curQ = state.filters[qKey];
    const list = items.filter(x => curQ === 0 || x.quality === curQ);
    const shown = list.slice(0, state.pageLimit);
    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">${title}</h2>
          <p class="section-desc">共 ${list.length} 条 · ${desc}</p>
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">品质：</span>
          ${quals.map(([q, lbl]) => `<button class="pill ${curQ === q ? 'active' : ''}" data-f-gear-q="${qKey}:${q}">${lbl}</button>`).join('')}
        </div>
      </div>
      <div class="card-grid compact">${shown.map(x => gearCardHtml(x, kind)).join('')}</div>
      ${list.length > shown.length ? `<div class="load-more-wrap"><button class="btn-primary" id="loadMoreBtn">加载更多（剩余 ${list.length - shown.length} 条）</button></div>` : ''}
    `;
  }

  function renderEffects() {
    const tab = state.filters.effectTab;
    const tabs = [
      ['blessings', `正面祝福 (${DATA.blessings.length})`],
      ['mutations', `敌方突变 (${DATA.mutations.length})`],
      ['bossFactors', `Boss 专属因子 (${DATA.bossFactors.length})`],
    ];
    const list = DATA[tab] || [];
    const shown = list.slice(0, state.pageLimit);
    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">祝福 · 突变 · Boss 因子</h2>
          <p class="section-desc">查询全部正负面战场词条与高难 Boss 专属机制</p>
        </div>
      </div>
      <div class="filter-bar">
        ${tabs.map(([id, lbl]) => `<button class="pill ${tab === id ? 'active' : ''}" data-f-eff-tab="${id}">${lbl}</button>`).join('')}
      </div>
      <div class="card-grid compact">${shown.map(effectCardHtml).join('')}</div>
      ${list.length > shown.length ? `<div class="load-more-wrap"><button class="btn-primary" id="loadMoreBtn">加载更多（剩余 ${list.length - shown.length} 条）</button></div>` : ''}
    `;
  }

  function renderEvents() {
    const filters = ['全部', '正面奇遇', '抉择事件', '风险挑战', '指挥官专属'];
    const cur = state.filters.eventFilter;
    const list = DATA.events.filter(ev => {
      if (cur === '全部') return true;
      if (cur === '指挥官专属') return (ev.commanders || []).length > 0;
      return ev.typeLabel === cur;
    });
    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">星图随机事件</h2>
          <p class="section-desc">共 ${list.length} 个事件 · 点击任意事件卡片查看完整剧情、所有选项及对应结局</p>
        </div>
      </div>
      <div class="filter-bar">
        <div class="filter-group">
          <span class="filter-label">分类：</span>
          ${filters.map(f => `<button class="pill ${cur === f ? 'active' : ''}" data-f-ev="${f}">${f}</button>`).join('')}
        </div>
      </div>
      <div class="card-grid">${list.map(eventCardHtml).join('')}</div>
    `;
  }

  function renderMechanics() {
    return `
      <div class="section-head">
        <div>
          <h2 class="section-title">核心玩法与机制速查</h2>
          <p class="section-desc">面向新老玩家的星际尖塔核心规则汇总</p>
        </div>
      </div>
      ${DATA.mechanics.map(m => `
        <section class="mech-card">
          <h3>${esc(m.title)} <span class="tag">${esc(m.tag)}</span></h3>
          <ul>${m.points.map(p => `<li>${esc(p)}</li>`).join('')}</ul>
        </section>
      `).join('')}
    `;
  }

  function renderMain() {
    const main = $('appMain');
    if (state.query.trim()) {
      main.innerHTML = renderSearchResults(state.query.trim());
      return;
    }
    switch (state.route) {
      case 'commanders': main.innerHTML = renderCommanders(); break;
      case 'units': main.innerHTML = renderUnits(); break;
      case 'tech': main.innerHTML = renderTech(); break;
      case 'relics': main.innerHTML = renderGearList('relic', '遗物图鉴', '全程被动生效的远征遗物与指挥官专属遗物', DATA.relics, 'relicQuality'); break;
      case 'supports': main.innerHTML = renderGearList('support', '支援栏道具', '6 格支援栏局内即时主动支援（战斗中点击使用，用后消耗）', DATA.supports, 'supportQuality'); break;
      case 'effects': main.innerHTML = renderEffects(); break;
      case 'events': main.innerHTML = renderEvents(); break;
      case 'mechanics': main.innerHTML = renderMechanics(); break;
      default: main.innerHTML = renderHome(); break;
    }
  }

  // Event delegation
  document.addEventListener('click', e => {
    const navBtn = e.target.closest('[data-route]');
    if (navBtn) {
      state.query = '';
      $('globalSearch').value = '';
      setRoute(navBtn.dataset.route);
      return;
    }
    const jump = e.target.closest('[data-jump]');
    if (jump) { setRoute(jump.dataset.jump); return; }

    const jumpCmd = e.target.closest('[data-jump-cmd]');
    if (jumpCmd) {
      state.commanderId = jumpCmd.dataset.jumpCmd;
      setRoute('commanders');
      return;
    }
    const cmdBtn = e.target.closest('[data-cmd]');
    if (cmdBtn) {
      state.commanderId = cmdBtn.dataset.cmd;
      renderMain();
      return;
    }

    const fUR = e.target.closest('[data-f-unit-race]');
    if (fUR) { state.filters.unitRace = fUR.dataset.fUnitRace; state.pageLimit = 60; renderMain(); return; }
    const fUS = e.target.closest('[data-f-unit-sub]');
    if (fUS) { state.filters.unitSub = fUS.dataset.fUnitSub; state.pageLimit = 60; renderMain(); return; }

    const fTR = e.target.closest('[data-f-tech-race]');
    if (fTR) { state.filters.techRace = fTR.dataset.fTechRace; state.pageLimit = 60; renderMain(); return; }
    const fTC = e.target.closest('[data-f-tech-cat]');
    if (fTC) { state.filters.techCat = fTC.dataset.fTechCat; state.pageLimit = 60; renderMain(); return; }
    const fTQ = e.target.closest('[data-f-tech-q]');
    if (fTQ) { state.filters.techQuality = Number(fTQ.dataset.fTechQ); state.pageLimit = 60; renderMain(); return; }

    const fGQ = e.target.closest('[data-f-gear-q]');
    if (fGQ) {
      const [k, q] = fGQ.dataset.fGearQ.split(':');
      state.filters[k] = Number(q);
      state.pageLimit = 60;
      renderMain();
      return;
    }
    const fET = e.target.closest('[data-f-eff-tab]');
    if (fET) { state.filters.effectTab = fET.dataset.fEffTab; state.pageLimit = 60; renderMain(); return; }
    const fEv = e.target.closest('[data-f-ev]');
    if (fEv) { state.filters.eventFilter = fEv.dataset.fEv; renderMain(); return; }

    if (e.target.id === 'loadMoreBtn') {
      state.pageLimit += 80;
      renderMain();
      return;
    }

    const openU = e.target.closest('[data-open-unit]');
    if (openU) {
      const u = unitById.get(openU.dataset.openUnit);
      if (u) openUnitDrawer(u);
      return;
    }
    const openT = e.target.closest('[data-open-tech]');
    if (openT) {
      const t = techById.get(openT.dataset.openTech);
      if (t) openTechDrawer(t);
      return;
    }
    const openG = e.target.closest('[data-open-gear]');
    if (openG) {
      const [kind, ...rest] = openG.dataset.openGear.split(':');
      const id = rest.join(':');
      const pool = kind === 'relic' ? DATA.relics : DATA.supports;
      const it = pool.find(x => x.id === id);
      if (it) openGenericDrawer(it, kind === 'relic' ? '冒险遗物' : '局内即时支援');
      return;
    }
    const openE = e.target.closest('[data-open-effect]');
    if (openE) {
      const id = openE.dataset.openEffect;
      const all = [...DATA.blessings, ...DATA.mutations, ...DATA.bossFactors];
      const it = all.find(x => x.id === id);
      if (it) openGenericDrawer(it, it.qualityName);
      return;
    }
    const openEv = e.target.closest('[data-open-event]');
    if (openEv) {
      const ev = DATA.events.find(x => x.id === openEv.dataset.openEvent);
      if (ev) openEventDrawer(ev);
      return;
    }
    const openL = e.target.closest('[data-open-lobby]');
    if (openL) {
      const [cid, ...rest] = openL.dataset.openLobby.split(':');
      const nm = rest.join(':');
      const cmd = DATA.commanders.find(c => c.id === cid);
      const row = [...(cmd?.startingUnits || []), ...(cmd?.defenses || []), ...(cmd?.units || [])].find(x => x.name === nm);
      if (row) openGenericDrawer(row, `${cmd.name} · ${row.group}`);
      return;
    }
  });

  $('globalSearch').addEventListener('input', e => {
    state.query = e.target.value;
    renderMain();
  });
  $('menuToggle').addEventListener('click', () => $('sidebar').classList.toggle('open'));
  $('drawerClose').addEventListener('click', closeDrawer);
  $('drawerBackdrop').addEventListener('click', e => { if (e.target === $('drawerBackdrop')) closeDrawer(); });

  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      $('globalSearch').focus();
      $('globalSearch').select();
    } else if (e.key === 'Escape') {
      closeDrawer();
    }
  });

  // Init from hash
  const initialHash = (location.hash || '').replace(/^#/, '');
  setRoute(initialHash || 'home');
})();
