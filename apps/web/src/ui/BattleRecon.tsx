import { useEffect, useRef, useState, type ReactNode } from "react";
import type { BriefingFrame } from "../protocol/frames";
import { AssetImage } from "./AssetImage";
import { Button, Tabs } from "./commander/kit";
import { Frame } from "./monohud";
import "./BattleRecon.css";

type Intel = NonNullable<BriefingFrame["terrainIntel"]>;
type Kind = Intel["sites"][number]["kind"];
const marks: Record<Kind, string> = { base: "基地", minerals: "矿区", gas: "瓦斯", watch: "瞭望塔", danger: "敌据点" };
const races: Record<string, string> = { 人类: "terran", 星灵: "protoss", 异虫: "zerg" };
const layers = [
  { key: "planet", label: <><svg viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="8" /><ellipse cx="12" cy="12" rx="12" ry="3" transform="rotate(-32 12 12)" /></svg>星球概览</> },
  { key: "map", label: <><svg viewBox="0 0 24 24" aria-hidden><path d="M2 6 9 3l6 3 7-3v15l-7 3-6-3-7 3Zm7-3v15m6-12v15" /></svg>战场地形</> },
];

function Mark({ kind }: { kind: Kind }) {
  return <svg viewBox="0 0 20 20" className="bf-mark" data-site={kind} aria-hidden>
    {kind === "base" && <path d="M10 1 18 6v8l-8 5-8-5V6Z M7 8h6v5H7Z" fillRule="evenodd" />}
    {kind === "minerals" && <path d="M1 10 4 6l4 4-1 7Zm5-4 4-5 4 5-4 12Zm7 4 4-4 2 4-6 7Z" />}
    {kind === "gas" && <><circle cx="10" cy="10" r="7" /><circle cx="10" cy="10" r="3" fill="#10201d" /></>}
    {kind === "watch" && <path d="M2 10 10 1l8 9-8 9Zm5 0 3 4 3-4-3-4Z" fillRule="evenodd" />}
    {kind === "danger" && <path d="m10 1 9 16H1Zm0 6-1 5h2Z" fillRule="evenodd" />}
  </svg>;
}

function Relief({ intel }: { intel: Intel }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = canvas.current;
    if (!el || !intel.relief) return;
    const { width, height } = intel;
    if (width < 1 || height < 1 || width > 512 || height > 512) return;
    let raw: string;
    try { raw = atob(intel.relief); } catch { return; }
    if (raw.length !== (width+1)*(height+1)) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    // Interpolate the native grid. Derivatives give directional relief and
    // let contour strokes retain their thickness on steep ledges.
    const scale = Math.min(8, 1024 / Math.max(width, height));
    const w = el.width = Math.round(width * scale);
    const h = el.height = Math.round(height * scale);
    const pixels = ctx.createImageData(w,h);
    const z = new Float32Array(w*h);
    for (let y = 0; y < h; y++) {
      const v = y*height/h, fy = v%1;
      for (let x = 0; x < w; x++) {
        const u = x*width/w, fx = u%1;
        const n = Math.floor(v)*(width+1) + Math.floor(u);
        const a = raw.charCodeAt(n)*(1-fx)+raw.charCodeAt(n+1)*fx;
        const b = raw.charCodeAt(n+width+1)*(1-fx)+raw.charCodeAt(n+width+2)*fx;
        z[y*w+x] = a*(1-fy)+b*fy;
      }
    }
    for (let i = 0; i < z.length; i++) {
      const dx = i%w === 0 || i%w === w-1 ? 0 : z[i+1]-z[i-1];
      const dy = i < w || i >= w*(h-1) ? 0 : z[i+w]-z[i-w];
      const slope = Math.sqrt(dx*dx+dy*dy);
      const altitude = z[i]/255;
      const contour = Math.max(0, 1-Math.abs((z[i]+12)%24-12)/Math.max(.01,Math.min(4,slope*.6)));
      const light = (dx+dy)/(3+slope)*32 + contour*21;
      const j = i*4;
      pixels.data[j] = 3+altitude*42+light*.82;
      pixels.data[j+1] = 16+altitude*90+light*1.35;
      pixels.data[j+2] = 28+altitude*98+light*1.5;
      pixels.data[j+3] = 255;
    }
    ctx.putImageData(pixels,0,0);
  }, [intel]);
  return <canvas ref={canvas} aria-hidden />;
}

function Terrain({ terrain, intel, title, fail }: {
  terrain: string; intel?: Intel; title: string; fail: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [expanded, setExpanded] = useState(false);
  const [ratio, setRatio] = useState(intel ? intel.width / intel.height : 1);
  const [hidden, setHidden] = useState<Kind[]>([]);
  const [routeVisible, setRouteVisible] = useState(true);
  const [original, setOriginal] = useState(false);
  const [focus, setFocus] = useState<Kind | null>(null);
  const sites = intel?.sites ?? [];
  const route = intel?.escortRoute;
  const finish = route?.at(-1);
  const kinds = (Object.keys(marks) as Kind[]).filter(kind => sites.some(site => site.kind === kind));
  const relief = intel?.relief && !original;
  const display = (large: boolean) => (
    <div className="bf-scan">
      <div className="bf-survey">
        <div className="bf-planet bf-terrain">
          <div className="bf-terrain-field">
            <div className="bf-terrain-image" data-relief={!!relief} style={{ width: `min(100cqw, ${100 * ratio}cqh)`, aspectRatio: ratio }}>
              <img src={terrain} alt={title+"地形图"} onError={fail} onLoad={({currentTarget: im}) => setRatio(im.naturalWidth/im.naturalHeight)} />
              {relief && <Relief intel={intel} />}
              <div className="bf-graticule" aria-hidden />
              {route && finish && routeVisible && <>
                <svg className="bf-convoy" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="殖民地至太空港的车队路线">
                  <polyline points={route.map(pair => pair.join(",")).join(" ")} fill="none" vectorEffect="non-scaling-stroke" />
                </svg>
                <i className="bf-port" title="太空港" style={{left:finish[0]+"%",top:finish[1]+"%"}} />
              </>}
              {sites.map(({kind, x, y}, i) => !hidden.includes(kind) && (
                <span key={i} className="bf-site" data-emphasis={focus ? (focus === kind ? "on" : "off") : undefined}
                  title={marks[kind]} style={{left:x+"%",top:y+"%"}}>
                  <Mark kind={kind} />
                </span>
              ))}
              {["A","B","C","D"].map((s,i)=><span className="bf-axis-col" key={s} style={{left:(i+.5)*25+"%"}}>{s}</span>)}
              {[1,2,3,4].map((s,i)=><span className="bf-axis-row" key={s} style={{top:(i+.5)*25+"%"}}>{s}</span>)}
            </div>
          </div>
          <Frame className="bf-planet-frame" enter={false} aria-hidden />
        </div>
        <div className="bf-legend" role="group" aria-label="地形图层">
          {large && <h2>{title}</h2>}
          <div className="bf-layer-title">地图图层</div>
          {kinds.map(kind => {
            const visible = !hidden.includes(kind);
            const label = marks[kind];
            return <div key={kind} onMouseEnter={()=>setFocus(kind)} onMouseLeave={()=>setFocus(null)}
              onFocus={()=>setFocus(kind)} onBlur={()=>setFocus(null)}>
              <Button size="sm" variant="ghost" className={visible ? "bf-key" : "bf-key bf-off"}
                title={(visible ? "隐藏" : "显示") + label} ariaLabel={(visible ? "隐藏" : "显示") + label}
                onClick={() => setHidden(visible ? [...hidden, kind] : hidden.filter(value => value !== kind))}>
                <Mark kind={kind} />{label}
                <span className="bf-count">{sites.filter(s => s.kind === kind).length}</span>
                <i className="bf-switch" aria-hidden />
              </Button>
            </div>;
          })}
          {route && <Button size="sm" variant="ghost" className={routeVisible ? "bf-key" : "bf-key bf-off"}
            title="殖民地至太空港的车队路线" ariaLabel={routeVisible ? "隐藏护送路线" : "显示护送路线"} onClick={() => setRouteVisible(!routeVisible)}>
            <span className="bf-route-key" aria-hidden />护送路线<i className="bf-switch" aria-hidden />
          </Button>}
          {!route && !kinds.length && <span className="bf-map-note">暂无预设点位</span>}
          {large && <div className="bf-map-note">标记来自地图预设，不含战斗中出现的增援。{route && "金色虚线为车队前往太空港的路线。"}</div>}
        </div>
      </div>
      <div className="bf-map-tools">
        {intel?.relief && <Button size="sm" variant="ghost" className="bf-view-btn" onClick={()=>setOriginal(!original)}>
          <svg viewBox="0 0 20 20" aria-hidden><path d="m2 7 8-4 8 4-8 4z M2 10l8 4 8-4M2 13l8 4 8-4" /></svg>
          {original ? "立体地形" : "查看原图"}
        </Button>}
        <span>{intel ? `${intel.width} × ${intel.height} 格` : "战场地形"}</span>
        <Button size="sm" className="bf-view-btn" onClick={() => {
          if (large) dialog.current?.close();
          else { setExpanded(true); dialog.current?.showModal(); }
        }}>
          <svg viewBox="0 0 20 20" aria-hidden><path d={large ? "M8 3v5H3m9-5v5h5M3 12h5v5m4 0v-5h5" : "M3 8V3h5m4 0h5v5M3 12v5h5m4 0h5v-5"} /></svg>
          {large ? "返回简报" : "放大地图"}
        </Button>
      </div>
    </div>
  );
  return <>
    {display(false)}
    <dialog className="bf-map-dialog" ref={dialog} aria-label={title + "战场地形"} onClose={() => { setExpanded(false); setFocus(null); }}>
      {expanded && display(true)}
    </dialog>
  </>;
}

export function BattleRecon({ terrain, enemies, intel, title, children }: {
  terrain?: string | null;
  enemies?: string[];
  intel?: Intel;
  title: string;
  children: ReactNode;
}) {
  const [layer, setLayer] = useState("planet");
  const [failed, setFailed] = useState(false);
  const available = !!terrain && !failed;
  return (
    <section aria-label="战场侦察" className="bf-recon">
      {available && <Tabs items={layers} value={layer} onChange={setLayer} ariaLabel="侦察视图" />}
      {available && layer === "map" ? (
        <Terrain terrain={terrain} intel={intel} title={title} fail={() => setFailed(true)} />
      ) : children}
      <div className="bf-enemies">
        <span>敌方种族</span>
        {enemies?.length ? [...new Set(enemies)].map(race => (
          <strong key={race}>
            {races[race] && <AssetImage path={`assets/commanders/race_${races[race]}.png`} fit="contain" width={32} height={32} />}
            {race}
          </strong>
        )) : <span>尚未探明</span>}
      </div>
    </section>
  );
}
