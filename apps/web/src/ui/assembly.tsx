import { useEffect, useMemo, useRef, useState } from "react";
import { HudButton, HudInput, HudPanel, HudProvider } from "./hud";
import { AssetImage } from "./AssetImage";
import { FeedbackLink } from "./FeedbackLink";
import { WebViewHost, type WebViewHostHandle } from "../stage3d/WebViewHost";
import { abathurStageAssets } from "../stage3d/prefetch";
import { useDisplay } from "../screens/settings/display";
import "./assembly.css";

const nodes = { head:"口器", crown:"头冠", arms:"前肢", extra:"副肢", back:"前背", spine:"后背", flanks:"体侧", legs:"步足" };
const bodies = {
  roach: { name:"蟑螂", icon:"unit-zerg-roach", air:false, heavy:false },
  hydralisk: { name:"刺蛇", icon:"unit-zerg-hydralisk", air:false, heavy:false },
  ravager: { name:"破坏者", icon:"unit-zerg-ravager", air:false, heavy:true },
  mutalisk: { name:"异龙", icon:"unit-zerg-mutalisk", air:true, heavy:false },
  broodlord: { name:"巢虫领主", icon:"unit-zerg-broodlord", air:true, heavy:false },
  viper: { name:"飞蛇", icon:"unit-zerg-viper", air:true, heavy:false },
  guardian: { name:"守卫", icon:"unit-zerg-primalguardian", air:true, heavy:false },
  devourer: { name:"吞噬者", icon:"unit-zerg-devourerex3", air:true, heavy:false },
  lurker: { name:"潜伏者", icon:"unit-zerg-lurker", air:false, heavy:false },
  leviathan: { name:"利维坦", icon:"unit-zerg-leviathan", air:true, heavy:true },
  brutalisk: { name:"莽兽", icon:"unit-zerg-brutalisk", air:false, heavy:true },
  overlord: { name:"王虫", icon:"unit-zerg-overlord@scbw", air:true, heavy:false },
  drone: { name:"工蜂", icon:"unit-zerg-drone", air:false, heavy:false },
  swarmhost: { name:"虫群宿主", icon:"unit-zerg-swarmhost", air:false, heavy:true },
};
type Body = keyof typeof bodies;
function asBody(key?: string): Body {
  if (key === "bulwark") return "ravager";
  return key && Object.prototype.hasOwnProperty.call(bodies,key) ? key as Body : "roach";
}
const groups = { all:"全部", head:"头部", arms:"前肢", back:"背部", flanks:"体侧", legs:"步足" };
type Group = keyof typeof groups;
const groupOf = (k: Slot): Group => k === "crown" ? "head" : k === "extra" ? "arms" : k === "spine" ? "back" : k;

type Slot = keyof typeof nodes;
const slots = Object.keys(nodes) as Slot[];
type Part = {id:string; slot:Slot; name:string; icon:string; mesh:string; cost:number;
  trait:string; shape:number[]|null; boost:string; effects:Record<string,number>; bonus:Record<string,number>};
type Parts = Partial<Record<Slot,string>>;
export type Plan = { name:string; parts:Parts; body?:Body };
type Profile = {slots:Slot[]; mass:number; hp:number; minerals:number; gas:number; supply:number;
  time:number; speed:number; armor:number; power:number; range:number};
export type Workshop = {
  profiles:Record<Body,Profile>; library:Part[]; owned:string[]; ranks:Record<string,number>;
  discoveries:string[]; pairs:{id:string;needs:string[];name:string;text:string;effects:Record<string,number>}[];
};

function matched(needs:string[],ids:string[]) {
  return needs.filter((id,i)=>ids.includes(id)&&(i===0||id!==needs[0]||ids.indexOf(id)!==ids.lastIndexOf(id))).length;
}

function compile(workshop:Workshop, body:Body, parts:Parts) {
  const profile=workshop.profiles[body];
  const ids=Object.values(parts);
  const stats:Record<string,number>={armor:profile.armor,hp:profile.hp,range:profile.range,reach:0.5,
    damage:0,ranged:0,melee:0,toxin:0,haste:0,speed:0,shield:0,sight:9,regen:0};
  const pairs=workshop.pairs.filter(pair=>matched(pair.needs,ids)===2);
  let mass=0;
  for(const item of workshop.library) {
    const count=ids.filter(k=>k===item.id).length;
    if (!count) continue;
    mass+=item.cost*count;
    for(const [k,n] of Object.entries(item.effects)){
      const delta=n+(item.bonus[k]??0)*(workshop.ranks[item.id]??0);
      if(k==="slow" || k==="detector" || k==="speed" && ids.includes("wings")) stats[k]=Math.max(stats[k]??0,delta);
      else stats[k]=(stats[k]??0)+delta;
    }
  }
  for(const pair of pairs)for(const [k,n] of Object.entries(pair.effects))stats[k]=(stats[k]??0)+n;
  if(stats.detector)stats.detector=Math.min(13,stats.detector);
  if(parts.arms || parts.extra)stats.range=Math.max(stats.range,stats.reach+.5);
  const extra=Math.max(0,mass-50);
  const hit=(key:string)=>+(profile.power*(100+stats.damage+stats[key])/100+(key==="melee"?stats.toxin:0)).toFixed(2);
  return {pairs,mass,stats,hit,speed:(profile.speed*(100+stats.speed)/100).toFixed(2),
    time:Math.max(5,Math.round(profile.time*(100-(stats.incubation??0))/100)),
    minerals:Math.max(0,profile.minerals+5*Math.floor(extra/15)-(stats.discount??0)),
    gas:Math.max(0,profile.gas+5*Math.floor(extra/25)-(stats.gasSaving??0))};
}
const accepts = (k: Slot, c: Part) => c.slot === k || (groupOf(k) === "back" && groupOf(c.slot) === "back");
function migrate(initial?: Plan | null) {
  const p = {...initial?.parts};
  if (p.head === "crest") { p.crown = p.head; delete p.head; }
  if (p.arms === "blades") { p.extra = p.arms; delete p.arms; }
  return p;
}
const icon = (c: {icon: string}) => "assets/icons/btn-" + c.icon + ".png";

export type LabState = { unlocked: boolean; plan: Plan | null };
const motions = { Idle: "待机", Walk: "移动", Attack: "攻击" };

export function AssemblyRoster({plans,capacity,locked,onExit,save,workshop}: {
  workshop:Workshop;
  plans:Record<string,Plan>; capacity:number; locked?:boolean; onExit:()=>void;
  save:(slot:string,plan:Plan|null)=>Promise<void>;
}) {
  const [edit,setEdit]=useState<{slot:string; copy?:Plan}>();
  const [journal,showJournal]=useState(false);
  const [remove,setRemove]=useState<string>();
  const [busy,setBusy]=useState(false);
  const [warning,warn]=useState("");
  const list=Array.from({length:capacity},(_,i)=>String(i));
  const empty=list.find(k=>!plans[k]);
  useEffect(()=>{
    if(edit)return;
    const key=(e:KeyboardEvent)=>{ if(e.key==="Escape"&&!busy) remove ? setRemove(undefined) : journal ? showJournal(false) : onExit(); };
    window.addEventListener("keydown",key);
    return ()=>window.removeEventListener("keydown",key);
  },[edit,remove,busy,onExit,journal]);
  const find=(id?:string)=>workshop.library.find(c=>c.id===id);
  if(edit)return <AssemblyEditor workshop={workshop} initial={plans[edit.slot]??null} draft={edit.copy} slot={edit.slot}
    onExit={()=>setEdit(undefined)} locked={locked} save={plan=>save(edit.slot,plan)} />;
  if(journal)return <AssemblyJournal workshop={workshop} onExit={()=>showJournal(false)} full={!empty}
    assemble={plan=>{if(empty)setEdit({slot:empty,copy:plan});}}/>;
  const discard=async()=>{
    if(!remove||busy)return;
    setBusy(true);
    try{await save(remove,null); setRemove(undefined);warn("");}
    catch(e){warn(e instanceof Error?e.message:"操作失败");}
    finally{setBusy(false);}
  };
  return <HudProvider className="ab-lab ab-gallery" data-screen="facility">
    <header><HudButton block={false} onClick={onExit} disabled={!!remove}>返回</HudButton>
      <h1>实验体方案 <small>／ {Object.keys(plans).length} · {capacity}</small></h1>
      <span>{locked ? "本关已开始 · 仅可试装" : "组件已解锁　"+workshop.owned.length+" / "+workshop.library.length+"　 ·　下场战斗生效"}</span>
      <HudButton block={false} disabled={!!remove} onClick={()=>showJournal(true)}>联动图鉴　{workshop.discoveries.length} / {workshop.pairs.length}</HudButton>
    </header>
    <section className="ab-roster" ref={el=>{if(el)el.inert=!!remove;}}>
      {list.map((k,i)=>{
        const plan=plans[k], body=bodies[asBody(plan?.body)];
        const parts=migrate(plan);
        const air=!parts.legs&&(body.air||Object.values(parts).includes("wings"));
        const hasAttack=parts.head||parts.crown||parts.arms||parts.extra;
        return <HudPanel key={k} className="ab-entry" data-empty={!plan?"":undefined}>
          <HudButton data-plan={k} tone="row" onClick={()=>{warn("");setEdit({slot:k});}}>
            <small>{String(i+1).padStart(2,"0")}</small>
            {plan ? <>
              <AssetImage path={icon(body)} fit="contain" style={{width:"var(--ab-size)",height:"var(--ab-size)"}}/>
              <span><b title={plan.name}>{plan.name}</b><small>{body.name} · {air?"飞行":"地面"} · {hasAttack?air?"对空":"对地":"无攻击"}</small></span>
              <span className="ab-loadout">{workshop.profiles[asBody(plan.body)].slots.map(n=>{
                const c=find(parts[n]);
                return <i key={n} title={nodes[n]+" · "+(c?.name??"空槽")}>{c&&<AssetImage path={icon(c)} fit="contain" style={{width:"100%",height:"100%"}}/>}</i>;
              })}</span>
            </> : <span className="ab-add">＋　新建方案</span>}
          </HudButton>
          {plan && <nav>
            <HudButton disabled={!empty} onClick={()=>empty&&setEdit({slot:empty,copy:{...plan,name:plan.name.slice(0,12)+" 副本"}})}>复制装配</HudButton>
            <HudButton disabled={locked} onClick={()=>setRemove(k)}>{i<2?"恢复默认":"删除"}</HudButton>
          </nav>}
        </HudPanel>;
      })}
    </section>
    <footer><p>商店解锁组件，催化剂强化所有同款组件。复制方案可保留原型。</p><span>孵化场 / 虫穴 / 主巢　›　实验体孵化</span></footer>
    {remove&&<div className="ab-exit" role="alertdialog" aria-modal="true"><HudPanel>
      <h2>{Number(remove)<2?"恢复默认配装":"删除方案"}「{plans[remove]?.name}」？</h2>
      {warning&&<p>{warning}</p>}
      {warning&&<FeedbackLink/>}
      <nav><HudButton autoFocus disabled={busy} onClick={()=>setRemove(undefined)}>取消</HudButton><HudButton disabled={busy} tone="danger" onClick={discard}>确认</HudButton></nav>
    </HudPanel></div>}
  </HudProvider>;
}

function matchPair(workshop:Workshop,body:Body,pair:Workshop["pairs"][number]):Parts|undefined {
  const [a,b]=pair.needs.map(id=>workshop.library.find(part=>part.id===id)!);
  const {slots,mass}=workshop.profiles[body];
  if (a.cost+b.cost>mass) return;
  for(const x of slots) if(accepts(x,a)){
    const y=slots.find(k=>x!==k&&accepts(k,b));
    if(y)return {[x]:a.id,[y]:b.id};
  }
}

function AssemblyJournal({workshop,onExit,assemble,full}:{
  workshop:Workshop;onExit:()=>void;assemble:(plan:Plan)=>void;full:boolean;
}) {
  const [selected,selectBody]=useState<Body|"all">("all");
  const [ready,onlyReady]=useState(false);
  const seen=workshop.discoveries;
  const list=workshop.pairs.map(pair=>{
    const fits=(Object.keys(bodies) as Body[]).filter(body=>matchPair(workshop,body,pair));
    const items=pair.needs.map(id=>workshop.library.find(p=>p.id===id)!);
    const missing=items.filter((p,i)=>items.indexOf(p)===i&&!workshop.owned.includes(p.id));
    return {pair,fits,items,missing,discovered:seen.includes(pair.id)};
  }).filter(c=>(selected==="all"||c.fits.includes(selected))&&(!ready||!c.missing.length))
    .sort((a,b)=>a.missing.length-b.missing.length||Number(a.discovered)-Number(b.discovered));
  return <HudProvider className="ab-lab ab-book" data-screen="facility">
    <header><HudButton block={false} onClick={onExit}>返回</HudButton>
      <h1>联动图鉴 <small>已发现　{seen.length} / {workshop.pairs.length}</small></h1>
      <span>保存方案即可记录联动，删除方案后仍保留记录。</span>
      <HudButton block={false} selected={ready} onClick={()=>onlyReady(!ready)}>只看可装配</HudButton>
    </header>
    <section>
      <HudPanel className="ab-index">
        <HudButton tone="row" selected={selected==="all"} onClick={()=>selectBody("all")}>全部躯体</HudButton>
        {(Object.keys(bodies) as Body[]).map(k=><HudButton key={k} tone="row" selected={selected===k} onClick={()=>selectBody(k)}>
          <AssetImage path={icon(bodies[k])} fit="contain" style={{width:26,height:26}}/>{bodies[k].name}
        </HudButton>)}
      </HudPanel>
      <div key={selected+String(ready)} className="ab-recipes">
        {!list.length&&<p>暂无可装配的联动。取消「只看可装配」查看缺少的组件。</p>}
        {list.map(({pair,items,fits,missing,discovered})=>{
          const body=selected==="all"?fits[0]:selected;
          const parts=matchPair(workshop,body,pair)!;
          return <HudPanel key={pair.id} className="ab-recipe" data-seen={discovered||undefined}>
            <h2>{discovered?pair.name:"未记录联动"}<small>{items[0].cost+items[1].cost} 生物质</small></h2>
            <div>{items.map((p,i)=><span key={i} data-missing={missing.includes(p)||undefined} title={p.trait}>
              <AssetImage path={icon(p)} fit="contain" style={{width:32,height:32}}/>{p.name}
            </span>)}</div>
            <p>{discovered?pair.text:missing.length?"可自由试装，解锁组件后才能保存。":"用这两个组件新建方案，观察额外效果。"}</p>
            <HudButton disabled={full} title={"适用躯体　"+fits.map(k=>bodies[k].name).join("、")}
              onClick={()=>assemble({name:discovered?pair.name:bodies[body].name+"实验体",body,parts})}>
              {full?"方案已满":"用"+bodies[body].name+"试装"}
            </HudButton>
          </HudPanel>;
        })}
      </div>
    </section>
    <footer><p>选择左侧躯体可限定试装范围。试装只使用空位，保存后才会加入出战方案。</p><span>匹配 {list.length} 组</span></footer>
  </HudProvider>;
}

export function AssemblyEditor({ initial, save, onExit, locked, draft, workshop, slot="2" }: {
  workshop:Workshop;
  draft?: Plan; slot?: string;
  initial: Plan | null; locked?: boolean; save: (p: Plan) => Promise<void>; onExit: () => void;
}) {
  const {library,profiles,owned,ranks}=workshop;
  const find=(id?:string)=>library.find(c=>id===c.id);
  const seed = initial ?? draft;
  const [name, rename] = useState(seed?.name ?? "实验体 "+String(Number(slot)+1).padStart(2,"0"));
  const [parts, equip] = useState<Parts>(() => migrate(seed));
  const [body, change] = useState<Body>(asBody(seed?.body));
  const [pick, choose] = useState<Body | null>(seed ? null : "roach");
  const [switching, setSwitching] = useState(false);
  const [hover, preview] = useState<Part>();
  const [drag, dragging] = useState<{part: Part; from?: Slot}>();
  const [focus, select] = useState<Slot>(profiles[body].slots[0]);
  const [filter, filterBy] = useState<Group>("all");
  const profile=profiles[body];
  const enabled=profile.slots;
  const fits=(c:Part)=>enabled.some(k=>accepts(k,c));
  const catalog=library.filter(c=>fits(c)&&(filter==="all"||groupOf(c.slot)===filter))
    .sort((a,b)=>Number(owned.includes(b.id))-Number(owned.includes(a.id)));
  function browse(k:Slot) {
    filterBy(groupOf(k)); preview(undefined); select(k);
  }
  function target(c:Part) {
    const match=enabled.filter(k=>accepts(k,c));
    return (filter!=="all" && match.includes(focus) ? focus : undefined)
      ?? (match.includes(c.slot)&&!parts[c.slot] ? c.slot : undefined)
      ?? match.find(k=>!parts[k]) ?? match.find(k=>parts[k]===c.id) ?? match[0];
  }
  const total=compile(workshop,body,parts).mass;
  const trialParts=hover ? {...parts,[target(hover)]:hover.id} : parts;
  const {mass:trial,stats,hit,minerals,gas,time,pairs,speed}=compile(workshop,body,trialParts);
  const missing=slots.filter(k=>parts[k]&&!enabled.includes(k));
  const over=total>profile.mass;
  const samples=slots.filter(k=>parts[k]&&!owned.includes(parts[k]!));
  const invalid=samples.length>0 || missing.length>0 || over || slot==="0"&&!parts.legs;
  const nextProfile=profiles[pick??body];
  const removed=slots.filter(k=>parts[k]&&!nextProfile.slots.includes(k));
  const flying = !trialParts.legs && (bodies[body].air || Object.values(trialParts).includes("wings"));
  const canWalk = !!parts.legs || bodies[body].air || Object.values(parts).includes("wings");
  const ranged = trialParts.head || trialParts.crown;
  const melee = trialParts.arms || trialParts.extra;
  const mode = flying ? "飞行" : "地面";
  const attack = !ranged && !melee ? "无攻击" : flying ? "仅对空" : "仅对地";
  const [motion, play] = useState("Idle");
  const [history, record] = useState<Parts[]>([]);
  const [busy, saving] = useState(false);
  const [notice, say] = useState("");
  const [leave, confirmExit] = useState(false);
  const [status, report] = useState("正在载入模型…");
  const stage = useRef<WebViewHostHandle>(null);
  const [ready, connected] = useState(false);
  // 预览页启动时加载 roach，再按 parts 逐个加载组件 GLB；父窗口提前取回并转入 iframe，
  // 使下载与 three.js 模块加载并行（见 stage3d/prefetch）。仅随已装配节点更新，悬停试装不触发重新获取。
  const prefetch = useMemo(
    () =>
      abathurStageAssets(
        pick
          ? []
          : slots.flatMap((k) => (parts[k] ? [{ slot: k, mesh: library.find((c) => c.id === parts[k])?.mesh ?? "" }] : [])),
        pick ?? body,
      ),
    [pick, body, parts, library],
  );
  const links = useRef<Partial<Record<Slot, SVGLineElement | null>>>({});
  const { effects } = useDisplay();
  const savedParts = migrate(initial);
  const dirty = body !== (asBody(initial?.body)) || name !== (initial?.name ?? "实验体 "+String(Number(slot)+1).padStart(2,"0")) || slots.some(k => parts[k] !== savedParts[k]);
  const item = hover ?? find(parts[focus]);
  const active = hover ? target(hover) : focus;
  const feasible=(pair: Workshop["pairs"][number])=>!!matchPair(workshop,body,pair);
  const near=workshop.pairs.filter(p=>matched(p.needs,Object.values(trialParts))===1
    && feasible(p));
  const hint=near.find(pair=>item&&pair.needs.includes(item.id))??near[0];
  const statusText=missing.length?"旧方案含不适配节点，请先卸下"+missing.map(k=>nodes[k]).join("、")
    :over?"超出 "+(total-profile.mass)+" 生物质":slot==="0"&&!parts.legs?"基础工蜂需保留步足":samples.length?"试装中 · "+samples.length+" 个节点需解锁":"";
  const exit = () => { if (!busy) dirty ? confirmExit(true) : onExit(); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !e.isComposing) {
        e.preventDefault();
        leave ? confirmExit(false) : pick && switching ? choose(null) : exit();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  useEffect(() => {
    if (!ready) return;
    const geometry=Object.fromEntries(Object.entries(trialParts).map(([k,id])=>[k,find(id)?.mesh]));
    const shapes=Object.fromEntries(Object.entries(trialParts).map(([k,id])=>[k,find(id)?.shape]));
    stage.current?.postMessage({ shapes:pick?{}:shapes, parts: pick ? {} : geometry, body:pick ?? body, picking:!!pick, flying:!pick && flying, motion:pick ? "Idle" : motion, effects });
  }, [parts, hover, motion, effects, ready, body, pick, focus, filter]);

  function apply(next: Parts) {
    if (busy || leave) return;
    record(h => [...h.slice(-29), parts]);
    if (!next.legs && motion === "Walk") play("Idle");
    equip(next); say(""); preview(undefined);
  }
  function install(c: Part, k: Slot = target(c)) {
    if(!enabled.includes(k))return;
    select(k);
    if (parts[k] !== c.id) apply({ ...parts, [k]: c.id });
    preview(undefined);
  }
  function unload(k: Slot) {
    if (!parts[k]) return;
    const next = {...parts};
    delete next[k]; apply(next); select(k); dragging(undefined);
  }
  function drop(k: Slot) {
    if (!drag || !enabled.includes(k) || !accepts(k,drag.part)) return;
    if (!drag.from) install(drag.part,k);
    else if (drag.from !== k) {
      const next = {...parts, [k]:drag.part.id};
      if (parts[k]) next[drag.from] = parts[k];
      else delete next[drag.from];
      apply(next); select(k);
    }
    dragging(undefined);
  }
  function socket(k: Slot, pin = false) {
    const c = find(parts[k]);
    if (!enabled.includes(k) && !c) return null;
    const available = drag && enabled.includes(k) && accepts(k,drag.part);
    const sample = samples.includes(k);
    const label = nodes[k]+" · "+(c?.name ?? "空槽")+(sample?" · 试装":"");
    return <HudButton key={k} className={pin ? "ab-pin" : "ab-tile"} data-slot={k} data-sample={sample||undefined}
      block={false} tone="row" selected={active===k} title={label + (c ? "　右键或拖回组件库卸下" : "")}
      aria-label={label} data-match={available ? "" : undefined} disabled={busy}
      draggable={!!c} onClick={() => browse(k)}
      onDragStart={e => { if (c) {e.dataTransfer.setData("text/plain",c.id); dragging({part:c,from:k}); preview(undefined);} }}
      onDragEnd={() => dragging(undefined)}
      onContextMenu={e => { e.preventDefault(); unload(k); }}
      onDragOver={e => { if (available) e.preventDefault(); }}
      onDrop={e => { e.preventDefault(); drop(k); }}>
      <span>{c ? <AssetImage path={icon(c)} fit="contain" style={{width:"100%",height:"100%"}} /> : "+"}</span>
      <small>{nodes[k]}</small>
    </HudButton>;
  }
  async function commit() {
    if (invalid || busy || locked) return;
    saving(true);
    try {
      const found=compile(workshop,body,parts).pairs.filter(p=>!workshop.discoveries.includes(p.id));
      await save({ name: name.trim(), parts, body });
      rename(name.trim()); say(found.length?"已记录新联动 · "+found.map(p=>p.name).join("、"):"已保存至当前旅程");
    } catch (e) { say(e instanceof Error ? e.message : "保存失败"); }
    finally { saving(false); }
  }
  return <HudProvider className="ab-lab" data-screen="facility">
    <header ref={el => { if (el) el.inert = leave; }}><HudButton block={false} onClick={exit}>返回</HudButton>
      <h1>生物编辑器 <small>／ 方案 {String(Number(slot)+1).padStart(2,"0")}</small></h1><span>{locked ? "本关已开始 · 仅可试装" : "当前旅程　／　下场战斗生效"}</span></header>
    <section className="ab-grid" ref={el => { if (el) el.inert = leave; }}>
      {pick ? <HudPanel className="ab-side ab-choices">
        <h2>选择躯体 <small>{Object.keys(bodies).length} 种</small></h2>
        <div className="ab-matrix">
          {(Object.keys(bodies) as Body[]).map(k => <HudButton key={k} data-body={k} aria-pressed={pick===k}
            tone="row" onClick={() => choose(k)} title={bodies[k].name}>
            <AssetImage path={icon(bodies[k])} fit="contain" style={{width:"var(--ab-icon)",height:"var(--ab-icon)"}} />
            <span>{bodies[k].name}</span>
          </HudButton>)}
        </div>
        <p>{removed.length ? "切换后将卸下"+removed.map(k=>nodes[k]).join("、")+"，组件仍保留在库中。" : "已装配的组件均可保留。"}</p>
      </HudPanel> : <HudPanel className="ab-side" data-unload={drag?.from ? "" : undefined}
        onDragOver={e => { if (drag?.from) e.preventDefault(); }}
        onDrop={e => { if (drag?.from) {e.preventDefault();unload(drag.from);} }}>
        <h2>组件库 <small>已拥有 {catalog.filter(c=>owned.includes(c.id)).length} / {catalog.length}</small></h2>
        <div className="ab-filters" role="group" aria-label="按节点分类">
          {(Object.keys(groups) as Group[]).map(k => <HudButton key={k} tone="row" selected={filter === k}
            disabled={k!=="all"&&!enabled.some(n=>groupOf(n)===k)} aria-pressed={filter === k} onClick={() => {filterBy(k); if(k!=="all") select(enabled.find(n=>groupOf(n)===k)??k);}}>{groups[k]}</HudButton>)}
        </div>
        <div className="ab-cards" key={filter}>
          {catalog.map(c => <HudButton key={c.id} tone="row" selected={Object.values(parts).includes(c.id)}
            aria-label={c.name + "　生物质 " + c.cost} aria-pressed={Object.values(parts).includes(c.id)}
            data-part={c.id} data-locked={!owned.includes(c.id)?"":undefined} disabled={busy}
            title={c.name+"　"+c.trait+(!owned.includes(c.id)?" · 商店解锁":"")} draggable
            onDragStart={e => { e.dataTransfer.setData("text/plain", c.id); dragging({part:c}); preview(undefined); }}
            onDragEnd={() => dragging(undefined)}
            onMouseEnter={() => !drag && preview(c)} onMouseLeave={() => preview(undefined)}
            onFocus={e => { if (e.target.matches(":focus-visible")) preview(c); }} onBlur={() => preview(undefined)}
            onClick={() => install(c)}>
            <span className="ab-card">
              <AssetImage path={"assets/icons/btn-" + c.icon + ".png"} fit="contain" style={{ width: "100%", height: "100%" }} />
              <b>{c.cost}</b>{!owned.includes(c.id)?<i>试</i>:ranks[c.id]?<i>{ranks[c.id]===1?"Ⅰ":"Ⅱ"}</i>:Object.values(parts).includes(c.id) && <i>{Object.values(parts).filter(v => v===c.id).length>1 ? "×2" : "✓"}</i>}
            </span>
            <span className="ab-part-name">{c.name.replace("巢虫领主","领主")}</span>
          </HudButton>)}
        </div>
        <p>金色虚线为试装 · 解锁后保存</p>
        <div className="ab-price"><h2><AssetImage path="assets/icons/btn-upgrade-zerg-abathur-biomass.png" fit="contain" style={{ width: 28, height: 28 }} />生物质</h2>
          <strong aria-live="polite" data-excess={trial>profile.mass||undefined}>{total}{hover && trial !== total && <em> → {trial}</em>} / {profile.mass}</strong>
          <progress max={profile.mass} value={trial} aria-label="生物质容量" />
          <p title="超过 50 生物质后，每满 15 增加 5 矿，每满 25 增加 5 气。">每套独立 · 超过 50 增加孵化费</p>
        </div>
      </HudPanel>}
      <section className="ab-center">
        <div className="ab-stage" data-drag={drag ? "" : undefined}>
          <WebViewHost ref={stage} title="阿巴瑟装配预览" page="commander-stage/v1/abathur/scene.html" prefetch={prefetch}
            style={{ inset: 0 }} onReady={() => connected(true)} onFail={() => report("模型加载失败，仍可编辑方案")}
            onMessage={raw => {
              const msg = raw as {type:string; points?: Partial<Record<Slot, number[]>>; error?:string};
              if (msg.type === "failed") report(msg.error ?? "预览不可用");
              if (msg.type === "loaded") report("");
              if (msg.type === "escape") exit();
              if (msg.points) for (const k of slots) {
                const el = links.current[k], pt = msg.points[k];
                if (el && pt) { el.setAttribute("x2", pt[0] + "%"); el.setAttribute("y2", pt[1] + "%"); el.style.visibility = "visible"; }
              }
            }}/>
          {!pick && <><svg className="ab-links" aria-hidden="true">
            {slots.map((k,i) => !enabled.includes(k)&&!parts[k]?null:<line key={k} ref={el => { links.current[k] = el; }}
              x1={i<4 ? "8%" : "92%"} y1={(14+(i%4)*24)+"%"}
              data-focus={active===k || (drag && accepts(k,drag.part)) ? "" : undefined} />)}
          </svg>
          {slots.map(k => socket(k,true))}</>}
          {status && <p role="status">{status}</p>}
        </div>
        {pick ? <p>拖动旋转　·　滚轮缩放　·　左右强制对称</p> :
          <div className="ab-reactions" aria-live="polite">
            <strong>{hover||samples.length?"试装":"当前"} · {pairs.length ? "联动 × "+pairs.length : "搭配提示"}</strong>
            <div>{pairs.map(pair=><p key={pair.name}><b>{!workshop.discoveries.includes(pair.id)&&"新 · "}{pair.name}</b>　{pair.text}</p>)}
              {hint && <p>{hint.needs.map(k=>find(k)?.name).join(" ＋ ")}　→　{workshop.discoveries.includes(hint.id)?hint.name:"未知联动"}</p>}
              {!pairs.length&&!hint&&<p>从左侧选择组件。匹配的组件会触发额外效果。</p>}
            </div>
          </div>}
        {pick ? <div className="ab-caption">{bodies[pick].name}</div> : <>
        <nav>{Object.entries(motions).map(([key, text]) =>
          <HudButton key={key} tone="row" disabled={key === "Walk" && !canWalk} selected={motion === key && (key !== "Walk" || canWalk)} onClick={() => play(key)}>{key === "Walk" && flying ? "飞行" : text}</HudButton>)}
          <HudButton onClick={() => stage.current?.postMessage({ reset: true })}>复位</HudButton></nav></>}
      </section>
      {pick ? <HudPanel className="ab-side ab-profile">
        <h2>躯体特性 <small>{nextProfile.slots.length} 节点 · {nextProfile.mass} 生物质</small></h2>
        <div className="ab-species">
          <AssetImage key={pick} path={icon(bodies[pick])} fit="contain" style={{width:58,height:58}} />
          <div><b>{bodies[pick].name}</b><small>{bodies[pick].air ? "飞行" : "地面"} · {bodies[pick].heavy ? "厚甲躯体" : "标准躯体"}</small></div>
        </div>
        <strong className="ab-trait">生命 {nextProfile.hp}　护甲 {nextProfile.armor}　移速 {nextProfile.speed}</strong>
        <p>基础伤害 {nextProfile.power}　基础射程 {nextProfile.range}<br/>
          {nextProfile.minerals} 矿　{nextProfile.gas} 气　{nextProfile.supply<0?"提供 8 人口":nextProfile.supply+" 人口"}　{nextProfile.time} 秒</p>
        <h2>可用节点</h2>
        <div className="ab-ports">{slots.map(k=><span key={k} data-fit={nextProfile.slots.includes(k)||undefined}>{nodes[k]}</span>)}</div>
        <p>{bodies[pick].air ? "天生飞行。若有步足节点，装配步足后转为地面形态。" : "装配双翼并卸下步足即可飞行。双翼和步足同时装配时保持地面形态，双翼提供移速。"}</p>
        <h2>装配指南</h2>
        <p><b>攻击</b>　口器、头冠提供远程攻击，前肢、副肢提供近战攻击。同时装配时按距离切换。</p>
        <p><b>目标</b>　地面形态仅对地，飞行形态仅对空。躯体本身不提供攻击。</p>
        <p><b>出战</b>　在孵化场、虫穴或主巢打开「实验体孵化」，按方案编号独立生产。</p>
      </HudPanel> : <HudPanel className="ab-side ab-details"><h2>单位名称
        {Number(slot)<2 ? <small>{bodies[body].name} · 基础</small> :
          <HudButton block={false} tone="row" disabled={busy} onClick={() => { setSwitching(true); choose(body); }}>{bodies[body].name}　切换</HudButton>}</h2>
        <HudInput value={name} maxLength={16} ariaLabel="单位名称" onChange={v => { if (!busy) rename(v); say(""); }} />
        <h2>装配节点 <small>{Object.keys(parts).length} / {enabled.length}</small></h2>
        <div className="ab-rack">{slots.map(k => socket(k))}</div>
        <div className="ab-attack">
          <b>{hover || samples.length ? "试装 · " : ""}{mode} · {attack}</b>
          <span>移速 {speed}　视野 {stats.sight}{stats.detector ? "　反隐 "+stats.detector : ""}</span>
          <span>生命 {stats.hp}　护甲 {Math.max(0,stats.armor)}{stats.shield>0?"　护盾 "+stats.shield:""}</span>
          {(melee||ranged)&&<span>间隔 {(2/(1+stats.haste/100)).toFixed(2)} 秒</span>}
          {(melee||ranged)&&<span>{melee ? "近战 "+hit("melee")+" / "+stats.reach+" 格" : ""}　{ranged ? "远程 "+hit("ranged")+" / "+stats.range+" 格" : ""}</span>}
          <b>{minerals} 矿　{gas} 气　{profile.supply<0?"提供 8 人口":profile.supply+" 人口"}　{time} 秒</b>
        </div>
        <div className="ab-inspect" key={item?.id??active}><h2>{item?.name ?? nodes[active]}<small>{item ? (owned.includes(item.id)?"":"未解锁 · ") + item.cost + " 生物质" : "空节点"}</small></h2>
        {item ? <><strong className="ab-trait">{item.trait}</strong>
          <p>催化 {ranks[item.id]??0} / 2　每级{item.boost}</p>
          {enabled.includes("spine")&&enabled.includes("back")&&groupOf(item.slot)==="back"&&<p>同款双装只计一次基础效果，另获联动。</p>}
          {workshop.pairs.filter(pair=>pair.needs.includes(item.id)).map(pair=>{
            const mate=find(pair.needs.find(k=>k!==item.id))??item;
            return <p key={pair.name} className="ab-mate" data-on={pairs.includes(pair)||undefined}>
              <b>{pairs.includes(pair)||workshop.discoveries.includes(pair.id)?pair.name:"联动线索"}</b> · {mate===item?"前后背各装一件":mate.name}{feasible(pair)?"":"（需换躯体）"}
              {(pairs.includes(pair)||workshop.discoveries.includes(pair.id))&&<><br/>{pair.text}</>}</p>;
          })}</> : <p>点击节点筛选。悬停试装，右键或拖回组件库卸下。</p>}
        </div>
        <HudButton disabled={!parts[active] || busy} onClick={() => unload(active)}>卸下{nodes[active]}组件</HudButton>
      </HudPanel>}
    </section>
    <footer ref={el => { if (el) el.inert = leave; }}>
      {pick ? <>
        <HudButton block={false} onClick={() => switching ? choose(null) : exit()}>取消</HudButton>
        <span>已选择　{bodies[pick].name}</span>
        <HudButton block={false} tone="hero" onClick={() => {const next={...parts};
          for(const k of removed)delete next[k];
          change(pick);equip(next);record([]);filterBy("all");select(nextProfile.slots[0]);
          choose(null);play("Idle");say("");preview(undefined);}}>进入装配</HudButton>
      </> : <>
      <HudButton block={false} disabled={!history.length || busy} onClick={() => { if (!history[history.length - 1].legs && motion === "Walk") play("Idle"); equip(history[history.length - 1]); record(history.slice(0,-1)); say(""); }}>撤销</HudButton>
      <HudButton block={false} disabled={!Object.keys(parts).length || busy} onClick={() => apply({})}>清空组件</HudButton>
      {samples.length>0&&<HudButton block={false} disabled={busy} onClick={()=>{
        const next={...parts};
        for(const k of samples)delete next[k];
        apply(next);
      }}>卸下试装</HudButton>}
      <span role="status">{statusText || notice || (!parts.head && !parts.crown && !parts.arms && !parts.extra ? "尚无攻击组件" : dirty ? "有未保存的更改" : "当前旅程 · 已装配")}</span>
      <span className="ab-meter" aria-label="已装配节点">{enabled.map(k => <i key={k} data-filled={!!parts[k]} />)}</span>
      <HudButton tone="hero" block={false} disabled={invalid || locked || busy || !name.trim() || !Object.keys(parts).length} onClick={commit}>保存方案</HudButton></>}
    </footer>
    {leave && <div className="ab-exit" role="alertdialog" aria-modal="true"><HudPanel>
      <h2>放弃未保存的更改？</h2><nav><HudButton autoFocus onClick={() => confirmExit(false)}>继续编辑</HudButton>
      <HudButton tone="danger" onClick={onExit}>放弃并返回</HudButton></nav>
    </HudPanel></div>}
  </HudProvider>;
}
