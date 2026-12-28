(() => {
  "use strict";
  const data = window.__WIKI_DATA__;
  if (!data) return;
  const el = id => document.getElementById(id);
  const main = el("main"), query = el("query"), menu = el("menu");
  const esc = text => String(text ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const source = path => location.protocol === "file:" ? window.__WIKI_ASSET_ALIASES__?.[path] ?? path : path;
  const img = (path, cls="", alt="") => '<img class="'+cls+'" alt="'+esc(alt)+'" src="'+esc(source(path))+'" loading="'+(cls||main.className==="home"?"eager":"lazy")+'">';
  const g = {
    search:"M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14Zm5-2 5 5",
    home:"M3 10 12 3l9 7v11h-7v-7h-4v7H3Z",
    mechanics:"M12 6 4 4v14l8 2 8-2V4Zm0 0v14",
    commanders:"M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21a8 6 0 0 1 16 0",
    units:"m12 2 9 5v10l-9 5-9-5V7Zm0 10 9-5m-9 5L3 7m9 5v10",
    tech:"M12 2v5m0 10v5M2 12h5m10 0h5M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3M12 17a5 5 0 1 1 0-10 5 5 0 0 1 0 10Z",
    relics:"m3 9 5-5h8l5 5-9 12Zm0 0h18M8 4l4 17 4-17",
    supports:"M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z",
    blessings:"m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z",
    mutations:"M6 3c0 9 12 9 12 18M18 3c0 9-12 9-12 18M7 6h10M7 18h10",
    bosses:"m3 4 5 5 4-6 4 6 5-5-2 13H5Zm3 17h12",
    events:"m12 2 10 10-10 10L2 12Zm0 6v5m0 3v.5",
    contacts:"M3 20v-6a9 9 0 0 1 18 0v6h-4v-7h4M3 13h4v7H3",
    swarm:"M3 4q9 3 9 16M21 4q-9 3-9 16M2 11l10 10 10-10M12 3v5",
    skills:"M14 2 4 14h7l-1 8 10-13h-7Z",
    primal:"M12 3q16 17 0 18-16-1 0-18Zm0 8v10m0-4 4-4",
    menu:"M3 6h18M3 12h18M3 18h18", arrow:"M9 6l6 6-6 6", back:"M20 12H4m7-7-7 7 7 7",
    save:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"
  };
  const svg = name => '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+g[name]+'"/></svg>';
  const {sections,rows} = data;
  const catalog = new Map(rows.map(r => [r.id,r]));
  const sets = Object.fromEntries(Object.keys(sections).map(k => [k,rows.filter(r=>r.section===k)]));
  const trainingEntry = r => r.trainingGroup ? {...r,section:"skills",group:r.trainingGroup} : r;
  sets.skills.push(...rows.filter(r=>r.trainingGroup).map(trainingEntry));
  const norm = str => str.normalize("NFKC").toLowerCase().replace(/[\s·，。.,()]/g,"");
  const index = rows.map(r => {
    const name = norm(r.name+" "+(r.alias||""));
    const text = norm([r.name,r.alias,sections[r.section],r.group,r.race,r.quality,r.description,
      r.trainingGroup && sections.skills,r.trainingGroup,
      ...[...r.facts||[],...r.details||[]].flat()].join(" "));
    return {r,name,text};
  });
  const route = (part, args={}) => {
    const params = new URLSearchParams(Object.entries(args).filter(([,v])=>v));
    return "#"+part+(params.size ? "?"+params : "");
  };
  const direct = id => route(catalog.get(id).section,{id});
  const tag = r => r.quality ? '<span class="quality q'+data.grades.indexOf(r.quality)+'">'+esc(r.quality)+'</span>' : "";
  const symbols = {start:"home",difficulty:"tech",nightmare:"bosses",store:"save",brood:"units",contracts:"contacts",council:"swarm",evolution:"relics",primal:"primal"};
  const icon = (r, cls="") => '<span class="icon '+cls+'">'+(r.icon ? img(r.icon) : svg(symbols[r.id.split(":")[1]]||r.section))+'</span>';
  const navlink = (k,title) => '<a data-key="'+k+'" href="#'+k+'">'+svg(k)+esc(title||sections[k])+
    (sets[k]?'<small>'+sets[k].length+'</small>':"")+'</a>';
  el("version").textContent="v"+data.version;
  menu.innerHTML=svg("menu");
  el("back").innerHTML=svg("back")+"<span>返回</span>";
  document.querySelector("#find label").innerHTML=svg("search");
  el("nav").innerHTML=navlink("home","资料总览")+[
    ["旅程",["mechanics","commanders","events"]],
    ["军备",["units","tech","relics","supports"]],
    ["战场",["blessings","mutations","bosses"]],
    ["指挥官专属",["contacts","swarm","skills","primal"]]
  ].map(([title,items])=>'<h3>'+title+'</h3>'+items.map(k=>navlink(k)).join("")).join("");
  function showMenu(show) {
    el("nav").classList.toggle("open",show);
    el("shade").hidden=!show;
    menu.setAttribute("aria-expanded",String(show));
  }
  menu.onclick=()=>showMenu(el("shade").hidden);
  el("shade").onclick=()=>showMenu(false);
  const homeLink = (id, hint) => {
    const r = catalog.get(id);
    return '<a class="quick" href="'+direct(id)+'">'+icon(r)+'<div><b>'+esc(r.name)+'</b><small>'+esc(hint)+'</small></div>'+svg("arrow")+'</a>';
  };
  const covers = [["units","单位与建筑"],["tech","科技与升级"],["relics","遗物图鉴"],["supports","战斗支援"]];
  function home() {
    main.className="home";
    main.innerHTML='<section class="cover">'+img(data.cover,"sky")+img(data.planet,"planet")+
      '<div><h1>星际尖塔</h1><p>指挥官、军备与战场规则</p></div><div class="jump">'+
      covers.map(([k,n])=>'<a href="#'+k+'">'+svg(k)+n+'</a>').join("")+'</div></section>'+
      '<div class="overview"><h2>指挥官档案</h2><div class="officers">'+sets.commanders.map(r=>
        '<a href="'+direct(r.id)+'">'+icon(r)+'<b>'+esc(r.name)+'</b></a>').join("")+'</div>'+
      '<div class="columns"><section><h2>旅程指南</h2>'+
      homeLink("mechanics:start","星图、整备与结算")+
      homeLink("mechanics:difficulty","初始军费与每关抽取上限")+
      homeLink("mechanics:nightmare","挑战规则与分区强化")+
      homeLink("mechanics:store","刷新费用与重抽")+
      '</section><section><h2>常用查阅</h2>'+
      homeLink("mechanics:brood","雷兽、潜伏者与巢虫领主")+
      homeLink("mechanics:contracts","好感度与人脉科技")+
      homeLink("mechanics:council","支援与异变天赋")+
      homeLink("mechanics:evolution","查看升级后的遗物效果")+
      '</section></div><footer>共 '+rows.length.toLocaleString("zh-CN")+' 条资料　·　版本 '+esc(data.version)+
      '<a download="星际尖塔资料库.json" href="data/wiki-data.json">'+svg("save")+'导出数据</a></footer></div>';
    main.scrollTop=0;
  }
  function priceText(r) {
    const facts=[...r.facts||[]];
    if (r.prices) {
      facts.push(["基础军费",r.prices[0]+""],["残酷军费",r.prices[1]+""]);
    }
    return facts.length ? '<dl>'+facts.map(([key,value])=>'<div><dt>'+esc(key)+'</dt><dd>'+esc(value)+'</dd></div>').join("")+'</dl>' : "";
  }
  function panel(r,compact) {
    const names=[sections[r.section],r.race,r.group].filter(Boolean);
    const links=Object.entries(r.links||{}).map(([title,ids])=>
      '<section class="related"><h3>'+esc(title)+'<small>'+ids.length+'</small></h3><div>'+
      ids.map(id=>{const t=catalog.get(id);return '<a href="'+direct(id)+'">'+icon(t)+'<span>'+esc(t.name)+'</span></a>'}).join("")+'</div></section>').join("");
    return '<article id="detail" tabindex="-1">'+(compact?'<button class="action" id="all">'+svg("back")+'返回列表</button>':"")+
      '<div class="subject">'+(r.section==="events"?"":icon(r,"big"))+'<div><small>'+names.map(esc).join("　/　")+'</small>'+
      '<h2>'+esc(r.name)+'</h2>'+tag(r)+(r.alias?'<small class="alias">'+esc(r.alias)+'</small>':"")+'</div></div>'+
      (r.section==="events" && r.icon?img(r.icon,"scene"):"")+
      '<p class="description">'+esc(r.description)+'</p>'+priceText(r)+
      (r.details||[]).map(([title,text])=>'<section class="entry"><h3>'+esc(title)+'</h3><p>'+esc(text)+'</p></section>').join("")+
      links+'</article>';
  }
  const filters=[["section","全部分类"],["race","全部种族"],["group","全部类型"],["quality","全部品质"]];
  function select(field,label,values,args) {
    const choices=[...new Set(values.map(r=>r[field]).filter(Boolean))];
    if (field==="section" && values.some(r=>r.trainingGroup) && !choices.includes("skills")) choices.push("skills");
    if (choices.length<2 && !args[field]) return "";
    if (field==="quality") choices.sort((a,b)=>data.grades.indexOf(a)-data.grades.indexOf(b));
    if (choices.every(n=>/\d+$/.test(n))) choices.sort((a,b)=>a.localeCompare(b,"zh",{numeric:true}));
    return '<select data-filter="'+field+'" aria-label="'+label+'"><option value="">'+label+'</option>'+
      choices.map(k=>'<option value="'+esc(k)+'"'+(args[field]===k?" selected":"")+'>'+esc(sections[k]||k)+'</option>').join("")+'</select>';
  }
  const mobile=matchMedia("(max-width: 740px)");
  let current={}, scrollKey="", oldTop=0, listSize=60;
  function updateLink(part,args,replace=false) {
    const url=route(part,args);
    if (url===location.hash) return;
    history[replace?"replaceState":"pushState"]({wiki:true}, "", url);
    draw();
  }
  function restoreList() {
    const {id,...args}=current.args;
    updateLink(current.part,args);
  }
  function searchRows(q) {
    const words=q.split(/\s+/).map(norm).filter(Boolean);
    const term=norm(q);
    return index.filter(e=>words.every(w=>e.text.includes(w))).map(e=>{
      const score = norm(e.r.name)===term ? 0 : e.name.startsWith(term) ? 1 : words.every(w=>e.name.includes(w)) ? 2 : 3;
      return {r:e.r, score};
    }).sort((a,b)=>a.score-b.score).map(m=>m.r);
  }
  function listing(k,args) {
    const search=k==="search";
    const matches=search ? searchRows(args.q||"") : sets[k];
    const base=search && args.section==="skills" ? matches.map(trainingEntry) : matches;
    const results=base.filter(r=>filters.every(([field])=>!args[field]||args[field]===r[field]));
    const chosen=results.find(r=>r.id===args.id);
    const selected=chosen||results[0];
    const show=mobile.matches && chosen;
    const key=route(k,{...args,id:""});
    const list=el("list");
    if (list && scrollKey===key) oldTop=list.scrollTop;
    if (scrollKey!==key) { oldTop=0; listSize=60; scrollKey=key; }
    const exportLink=search?"":'<a class="export" href="data/'+(k==="supports"?"consumables":k)+'.csv" download title="导出本栏目全部条目">'+svg("save")+' CSV</a>';
    const toolbar=filters.map(([field,label])=>field==="section" && !search || field==="group" && search && !args.section
      ? "" : select(field,label,search && args.section && field!=="section" ? base.filter(r=>r.section===args.section) : base,args)).join("");
    main.className="browse"+(show?" focused":"");
    main.scrollTop=0;
    main.innerHTML='<div class="tools"><div class="titleline"><h1>'+esc(sections[k]||"搜索结果")+'</h1><span role="status">'+results.length+' 条</span>'+exportLink+'</div>'+
      (toolbar?'<div class="filters">'+toolbar+'</div>':"")+'</div>'+
      (results.length ? '<div class="split"><section id="list" aria-label="条目"></section>'+panel(selected,mobile.matches)+'</div>' :
      '<div class="empty"><h2>没有匹配的条目</h2><p>试试更短的名称，或减少筛选条件。</p><a href="'+route(k,{q:args.q})+'">清除筛选</a>　<a href="#home">回到总览</a></div>');
    if (!selected) return;
    const container=el("list");
    const index=results.indexOf(selected);
    listSize=Math.max(index+1,listSize);
    const append=(start)=>{
      el("more")?.remove();
      container.insertAdjacentHTML("beforeend",results.slice(start,listSize).map(r=>
        '<a class="result" href="'+esc(route(k,{...args,id:r.id}))+'"'+(selected===r?' aria-current="true"':"")+'>'+
        icon(r)+'<div><b>'+esc(r.name)+'</b><small>'+esc([search?sections[r.section]:"",r.race,r.group].filter(Boolean).join(" · "))+'</small></div>'+
        tag(r)+'</a>').join("")+(results.length>listSize?'<button id="more">继续显示　'+listSize+' / '+results.length+'</button>':""));
    };
    append(0);
    container.scrollTop=oldTop;
    const active=container.querySelector('[aria-current]');
    if (chosen && !show && active && (active.offsetTop<container.scrollTop ||
        active.offsetTop+active.offsetHeight>container.scrollTop+container.clientHeight))
      container.scrollTop=active.offsetTop-container.clientHeight/3;
    container.onclick=event=>{
      if (event.target.id==="more") {
        const start=listSize; listSize+=60; append(start);
        container.children[start]?.focus({preventScroll:true});
      }
    };
    if (show) el("all").onclick=restoreList;
  }
  function draw() {
    showMenu(false);
    let [part,params]=location.hash.slice(1).split("?");
    const args=Object.fromEntries(new URLSearchParams(params));
    if (part==="effects") part="blessings";
    if (part==="techs") part="tech";
    if (part==="consumables") part="supports";
    if (!Object.hasOwn(sets,part) && part!=="search") part="home";
    current={part,args};
    if (document.activeElement!==query || part!=="search") query.value=args.q||"";
    for (const a of el("nav").querySelectorAll("a"))
      a.setAttribute("aria-current",a.dataset.key===part?"page":"false");
    el("back").disabled=part==="home" && !history.state?.wiki;
    if (part==="home") home(); else listing(part,args);
  }
  function back() {
    if (!el("shade").hidden) return showMenu(false);
    if (history.state?.wiki) history.back();
    else if (current.args.id) restoreList();
    else if (current.part!=="home") updateLink("home",{});
  }
  el("back").onclick=back;
  document.addEventListener("click",e=>{
    const link=e.target.closest('a[href^="#"]');
    if(!link || e.ctrlKey || e.shiftKey || e.metaKey || e.altKey || e.button!==0)return;
    e.preventDefault();
    const [k,p]=link.getAttribute("href").slice(1).split("?");
    const fromList=link.classList.contains("result");
    clearTimeout(timer);
    updateLink(k,Object.fromEntries(new URLSearchParams(p)),!mobile.matches && fromList && !!history.state?.wiki && !!current.args.id);
    showMenu(false);
    if(fromList && !mobile.matches) el("list")?.querySelector('[aria-current]')?.focus({preventScroll:true});
    else if(el("detail") && current.args.id) el("detail").focus({preventScroll:true});
    else main.focus({preventScroll:true});
  });
  main.onchange=e=>{
    const field=e.target.dataset.filter;
    if (!field)return;
    const args=field==="section"?{q:current.args.q}:current.args;
    updateLink(current.part,{...args,id:"",[field]:e.target.value});
    main.querySelector('[data-filter="'+field+'"]')?.focus();
  };
  let timer;
  function search() {
    clearTimeout(timer);
    const q=query.value.trim();
    if(current.part==="search" && q===current.args.q) return;
    if(q) updateLink("search",{q},current.part==="search" && !!history.state?.wiki && !current.args.id);
    else if(current.part==="search") updateLink("home",{});
  }
  query.oninput=e=>{clearTimeout(timer);if(!e.isComposing)timer=setTimeout(search,100)};
  query.oncompositionend=()=>{clearTimeout(timer);timer=setTimeout(search,100)};
  el("find").onsubmit=e=>{e.preventDefault();search();el("list")?.querySelector("a")?.focus()};
  document.addEventListener("keydown",e=>{
    if ((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k") {
      e.preventDefault();query.focus();query.select();
    } else if (e.key==="Escape" && !e.isComposing && e.target.tagName!=="SELECT") {
      e.preventDefault();
      if(query===document.activeElement && query.value){query.value="";search()} else back();
    } else if (e.target.matches("a.result") && ["ArrowDown","ArrowUp"].includes(e.key)) {
      e.preventDefault();
      (e.key==="ArrowDown"?e.target.nextElementSibling:e.target.previousElementSibling)?.focus();
    }
  });
  window.addEventListener("hashchange",()=>{clearTimeout(timer);draw()});
  mobile.addEventListener("change",draw);
  draw();
})();
