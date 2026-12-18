import { useEffect, useRef, useState } from "react";
import type { TrainingFrame } from "../../protocol/frames";
import { Button, Card, Chip, EmptyState, Grid, ItemIcon, Plate, Reveal, SectionHeader, Stack, Tabs } from "./index";
import "./training.css";

const pages = {manual:"手动主动",auto:"自动主动",passive:"被动技能"} as const;
export function Training({shop, balance, busy, buy}:{
  shop:TrainingFrame; balance:number; busy:boolean; buy:(token:string)=>Promise<unknown>;
}) {
  const [pick, setPick] = useState("");
  const [confirm,setConfirm] = useState("");
  const [message,setMessage]=useState("");
  const lock=useRef(false);
  const requested=useRef(-1);
  const [sending,setSending]=useState(false);
  const blocked=busy || sending;
  const rows=shop.rows;
  const selected=rows.find(r=>r.id===pick)??rows[0];
  useEffect(()=>{
    if(lock.current && shop.revision===requested.current)setMessage("操作未生效，已刷新当前配置");
    lock.current=false;setSending(false);setConfirm("");
  },[shop]);
  useEffect(()=>{
    if(!sending)return;
    const t=window.setTimeout(()=>{lock.current=false;setSending(false);setMessage("请刷新设施，确认交易结果")},5000);
    return ()=>window.clearTimeout(t);
  },[sending]);
  const act=(token:string,notice:string)=>{
    if(!token||busy||lock.current)return;
    requested.current=shop.revision;lock.current=true;setSending(true);setMessage(notice);setConfirm("");
    void buy(token).catch(()=>{lock.current=false;setSending(false);setMessage("连接中断，请检查交易结果")});
  };
  const select=(id:string)=>{setPick(id);setConfirm("");setMessage("")};
  return <Stack className="ht">
    <div className="ht-line">
      <SectionHeader title="本层技能" sub="每层刷新 4 项 · 购买后不补货"/>
      <Chip tone="gold">{busy?"战斗中暂停兑换":"已支出 "+shop.spent+" 点"}</Chip>
    </div>
    <div className="ht-body">
      <div className="ht-list" key={shop.cycle}>
        {rows.length===0?<EmptyState text="当前没有可供学习的技能"/>:
          <Grid min={198}>
            {rows.map((r,i)=><Reveal key={r.id} index={i}>
              <Card interactive selected={selected?.id===r.id}>
                <button className="ht-entry" aria-pressed={selected?.id===r.id} onClick={()=>select(r.id)}>
                  <ItemIcon icon={r.icon} quality={r.price>=7?3:2} size={44}/>
                  <span><b>{r.name}</b><small>{pages[r.category]} · {r.status||"可兑换"}</small></span>
                  <strong>{r.price} 点</strong>
                </button>
              </Card>
            </Reveal>)}
          </Grid>}
      </div>
      <Plate tone="raised" className="ht-side">
        {selected&&<Reveal key={selected.id}><Stack>
          <div className="ht-line"><ItemIcon icon={selected.icon} quality={3} size={58}/>
            <b>{selected.name}</b><Chip tone="accent">{pages[selected.category]}</Chip></div>
          <div className="ht-copy">{selected.description}</div>
            <SectionHeader title={"本次旅程永久掌握"} sub={selected.level+" 级"}/>
            {!selected.owned&&<div className="ht-line"><span>兑换后可用点数</span><strong>{balance>=selected.price?balance-selected.price:"还缺 "+(selected.price-balance)} 点</strong></div>}
            <small>掌握后自动生效，下场战斗可在对应技能页查看。</small>
              <Button block variant="primary" disabled={blocked||!selected.token}
                onClick={()=>confirm===selected.id?act(selected.token,selected.name+" · 已兑换"):setConfirm(selected.id)}>
                {selected.status||((confirm===selected.id?"确认支出 ":"兑换 · ")+selected.price+" 点")}</Button>
            {selected.undo&&<Button disabled={blocked} onClick={()=>confirm==="undo"?act(selected.undo!,"已撤销兑换"):setConfirm("undo")}>
              {confirm==="undo"?"确认撤销并返还 "+selected.price+" 点":"撤销本次整备购买"}</Button>}
            {confirm&&<Button onClick={()=>setConfirm("")}>取消</Button>}
            <small>与属性加点共用余额。重置属性不会返还购物支出。</small>
        </Stack></Reveal>}
        <Stack>
          <SectionHeader title="自动施法预留能量"/>
          <Tabs ariaLabel="预留能量" value={String(shop.reserve)} items={[0,25,50].map(n=>({key:String(n),label:n+" 点",disabled:blocked}))}
            onChange={v=>act(shop.reserves[Number(v)/25] ,"预留能量已更新")}/>
        </Stack>
        <div role="status" aria-live="polite" className="ht-notice">{sending?"正在同步…":message}</div>
      </Plate>
    </div>
  </Stack>
}
