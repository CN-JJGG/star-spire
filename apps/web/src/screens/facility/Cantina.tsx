import { useState } from "react";
import { ContactPortrait } from "../../ui/ContactPortrait";

import { AssetImage } from "../../ui/AssetImage";
import { Button, Card, Chip, EmptyState, Grid, Meter, Plate, Reveal, SectionHeader, Stack, Tabs } from "../../ui/commander";
import { highlightDescription } from "../../ui/textHighlights";

type Quote = { token:string; price:number; reason:string };
type Contact = { testLevels:Quote[]; locked:boolean; focused:boolean; focus:Quote; giftGain:number; pledge:Quote; chosen:boolean; portrait:string; promise:string; effect:string; escort:string; name:string; faction:string; value:number; level:number; gift:Quote; unlock:{name:string;need:number;quality:number;test:Quote|null;desc:string;order:Quote|null}[] };
type Offer = { title:string; desc:string; contact?:string; icon:string; quality?:number; kind:string; buy:Quote; lock:Quote; locked:boolean };
export type Market = { goods:Offer[]; contacts:Contact[]; upgrades:string[]; allies:string[]; expand:Quote; refresh:Quote; slots:number; count:number };
const ranks = ["相识","熟悉","信任","挚友","盟友","生死之交"];
const grades = ["","普通","精良","稀有","史诗"];
const colors = ["var(--ck-gold)","#adc3d4","#60e3aa","#65baff","#de91ff"];


const steps=[0,5,15,25,35,50];
const benefits=["普通支援 ×1","精良支援 ×2，指定委托人","稀有支援 ×2","定向订货","史诗支援 ×1，盟友承诺","呼叫增援数量翻倍，专属支援八折"];

function Network({contacts,action}:{contacts:Contact[];action:(q:Quote,label:string)=>React.ReactNode}) {
  const [index,select]=useState(0);
  const [tab,setTab]=useState("promise");
  const who=contacts[index];
  const current=contacts.find(c=>c.chosen);
  const focus=contacts.find(c=>c.focused);
  const next=who.level+1;
  return <div className="ry-network">
    <div className="ry-roster">
      <SectionHeader title="联络名册" sub={contacts.filter(c=>!c.locked).length+" / "+contacts.length}/>
      <div className="ry-directory">
        {contacts.map((r,i)=><Button key={r.portrait} variant={i===index?"primary":"default"} className="ry-person" onClick={()=>select(i)}>
          <span className="ry-nameplate" data-locked={r.locked}>
            <ContactPortrait id={r.portrait} avatar/>
            <span><b>{r.name}</b><small>{r.chosen?"★ ":""}{r.focused?"◆ ":""}{r.faction}</small></span>
            <span>{r.locked?"Ⅱ":r.value}</span>
          </span>
        </Button>)}
      </div>
      <small>Ⅱ 抵达边缘星区后解锁　◆ 指定委托人　★ 盟友承诺</small>
    </div>
    <Plate tone="raised" className="ry-record">
      <div className="ry-profile">
        <ContactPortrait key={who.portrait} id={who.portrait}/>
        <div className="ry-summary">
          <div className="ry-client"><strong>{who.name}</strong><Chip tone="gold">{who.locked?"边缘星区解锁":ranks[who.level]}</Chip></div>
          <div className="ry-client"><span>{who.faction}</span><b>{who.value} / 50</b></div>
          <Meter value={who.value} max={50} tone="gold"/>
          <p>{who.locked?"抵达边缘星区后，可接受这位联系人的委托、提供资助并购买专属商品。":next<steps.length?"再获得 "+(steps[next]-who.value)+" 点好感度　·　"+benefits[next]:benefits[5]}</p>
          {!who.locked && who.value<50 && action(who.gift,"资助 · 好感度 +"+who.giftGain)}
          {!who.locked && who.value>=5 && action(who.focus,who.focused?"取消指定委托人":focus?"替换委托人 · "+focus.name:"指定为委托人")}
        </div>
      </div>
      <div className="ry-levels">{steps.map((v,i)=><span key={v} data-reached={!who.locked && who.value>=v}><b>{v}</b>{ranks[i]}</span>)}</div>
      <Tabs ariaLabel="关系权益" value={tab} onChange={setTab} items={[
        {key:"promise",label:"盟友承诺"},{key:"goods",label:"专属商品"},{key:"levels",label:"关系进度"}]}/>
      {tab==="promise" && <>
        <section className="ry-promise" data-active={who.chosen}>
          <div className="ry-client"><strong>{who.promise}</strong><div>{who.locked||who.value<35?<Chip tone="gold">{who.locked?"未开放":"35 点解锁"}</Chip>:action(who.pledge,who.chosen?"撤下盟友承诺":current?"替换"+current.name+"的承诺":"启用盟友承诺")}</div></div>
          <p><b>全场持续</b>　{who.effect}</p>
          <p><b>呼叫增援</b>　{who.escort}</p>
          <small>指挥中心可在全图召唤，部队由你操控。所有基地共享 60 秒冷却，自动施法时在基地旁部署。{who.value>=50?"呼叫增援已翻倍。":"满级时呼叫增援翻倍。"}</small>
        </section>
      </>}
      {tab==="goods" && <>
        {who.testLevels.length>0 && <div className="ry-testing">
          <small>开发者测试 · 直接修改当前存档的好感度。试装不消耗军费和订货次数。</small>
          <div>{who.testLevels.map((q,i)=><span key={steps[i]}>{action(q,String(steps[i])+" 点")}</span>)}</div>
        </div>}
        <small>解锁后加入酒吧货池。25 点起可直接订购已解锁支援，每次胜利后恢复一次订购机会，所有联系人共享。</small>
        {who.unlock.map(u=><div className="ry-order" key={u.name}>
          <div><b style={{color:colors[u.quality]}}>{grades[u.quality]} · {u.name}</b><small>{u.desc}</small></div>
          <div className="ry-order-actions">
          {u.order?action(u.order,"订购"):<Chip tone={who.locked||who.value<u.need?"accent":"ok"}>{who.locked?"未开放":who.value<u.need?u.need+" 点解锁":"已解锁"}</Chip>}
          {u.test && action(u.test,"试装")}</div>
        </div>)}
      </>}
      {tab==="levels" && <>
        <p>悬赏每颗星提供 2 点好感度。每次资助增加 1 点好感度，同层可多次资助。初始费用为 150 军费，关系每升一级增加 25 军费。游骑兵互助基金可使资助费用降低 20%。</p>
        {steps.map((v,i)=><div key={v} className="ry-client"><Chip tone={!who.locked&&who.value>=v?"ok":"accent"}>{v} · {ranks[i]}</Chip><span>{benefits[i]}</span></div>)}
        <small>指定一名委托人后，下一次悬赏刷新必有其委托，完成额外获得 2 点好感度。可供商品因人而异。</small>
      </>}
    </Plate>
  </div>;
}

export function Cantina({data,buy,running}:{data?:Market;buy:(token:string)=>void;running:boolean}) {
  const [page,setPage] = useState("trade");
  if (!data) return <EmptyState text="正在连接酒吧终端…" />;
  const action = (q:Quote,label:string) => (
    <Button block variant="gold" disabled={running || !!q.reason} onClick={()=>buy(q.token)}>
      {q.reason || label}{q.price>0 && (q.reason==="" || q.reason==="军费不足") ? " · "+q.price+" 军费" : ""}
    </Button>
  );
  return <div className="ry-cantina">
    <div className="ry-nav">
      <Tabs ariaLabel="游骑兵酒吧" value={page} onChange={setPage} items={[
        {key:"trade",label:"军火交易"},{key:"network",label:"人脉网络"},{key:"ledger",label:data.allies.length ? "合同与科技" : "科技"}]}/>
      <span>支援 {data.count}/6　悬赏栏 {data.slots}/5</span>
    </div>
    <div key={page} className="ry-scroll">
      <Stack>
        {page==="trade" && <>
          <Plate tone="raised" className="ry-strip">
            <div><strong>本层货架</strong><p>每次胜利额外从已解锁支援中三选一。货架自动换货，锁定的商品保留。</p></div>
            <div>{action(data.expand,"扩建悬赏栏")}</div>
            <div>{action(data.refresh,data.refresh.price ? "刷新货架" : "免费刷新")}</div>
          </Plate>
          <Grid min={276}>
            {data.goods.map((r,i)=><Reveal key={r.title} index={i}>
              <Card interactive className="ry-product" stripe={colors[r.quality??0]}>
                <div className="ry-client">
                  <Chip tone={r.locked?"gold":"accent"}>{r.locked?"已锁定 · ":""}{grades[r.quality??0]}{r.kind}</Chip>
                  <span className="ry-contact-label">{data.contacts.filter(c=>c.name===r.contact).map(c=><ContactPortrait key={c.portrait} avatar id={c.portrait}/>)}{r.contact || "游骑兵"}</span>
                </div>
                <div className="ry-product-name">
                  <AssetImage path={r.icon} width={46} height={46} fit="contain"/>
                  <strong>{r.title}</strong>
                </div>
                <p>{highlightDescription(r.desc)}</p>
                <div className="ry-buy">
                  <Button disabled={running} variant={r.locked?"primary":"default"} onClick={()=>buy(r.lock.token)}>{r.locked?"解锁":"锁定"}</Button>
                  {action(r.buy,"购买")}
                </div>
              </Card>
            </Reveal>)}
          </Grid>
          {data.goods.length===0 && <EmptyState text="本层商品已售罄，可刷新货架。" />}
          <p>完成悬赏或在「人脉网络」资助联系人。好感度达到 5 开放精良支援并可指定委托人，15 开放稀有支援，35 开放史诗支援。有资格的商品从下次换货起加入候选。</p>
        </>}
        {page==="network" && <Network contacts={data.contacts} action={action}/>}
        {page==="ledger" && <>
          {data.allies.length>0 && <>
            <SectionHeader title="已签约盟军" sub="在局内支援栏上方点击「招募盟军」。从主基地出兵，消耗矿气和人口，每支编队独立冷却。"/>
            <Plate>{data.allies.join("　·　")}</Plate>
          </>}
          <SectionHeader title="游骑兵科技" sub="本次旅程持续生效"/>
          <Plate>{data.upgrades.join("　·　") || "尚未研发科技"}</Plate>
          <SectionHeader title="联合部队协议" sub="部署盟军时同步对应人类攻防，保留更高的原生等级。"/>
          <Plate>步兵 → 星灵近战、异虫地面部队　　载具 → 星灵机械、雷兽　　舰船 → 外族空军。星灵护盾随护甲同步。酒吧空投部队的最大生命值和普通攻击伤害在边缘星区提高 15%，在星灵之地和黑暗虚空提高 30%。</Plate>
        </>}
      </Stack>
    </div>
  </div>;
}
