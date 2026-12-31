import { useEffect, useRef, useState } from "react";
import type { TrainingExtra, TrainingFrame, TrainingRow } from "../../protocol/frames";
import { Button, Card, Chip, EmptyState, Grid, ItemIcon, Plate, Reveal, SectionHeader, Stack, rankName } from "./index";
import "./training.css";

type Offer = TrainingRow | TrainingExtra;
const pages = { manual: "手动主动", auto: "自动主动", passive: "被动技能", consumable: "异虫消耗品", queen: "虫母" };
const quality = (offer: Offer) => offer.source === "extra" ? offer.quality : offer.price >= 7 ? 3 : 2;

function OfferGrid({ rows, selected, select }: {
  rows: Offer[];
  selected?: Offer;
  select: (id: string) => void;
}) {
  return <Grid min={228} className="ht-grid">
    {rows.map((r, i) => (
      <Reveal key={r.id} index={i}>
        <Card interactive selected={selected?.id === r.id}>
          <button type="button" className="ht-entry" aria-pressed={selected?.id === r.id} onClick={() => select(r.id)}>
            <ItemIcon icon={r.icon} quality={quality(r)} size={44} />
            <span>
              <b>{r.name}</b>
              <small>{pages[r.category]} · {r.status || (r.source === "extra" ? rankName(r.quality) : "可兑换")}</small>
            </span>
            <strong>{r.price} 点</strong>
          </button>
        </Card>
      </Reveal>
    ))}
  </Grid>;
}

const descriptions = {
  consumable: ["一次性支援", "兑换后放入支援栏，可在战斗中使用一次。"],
  queen: ["本次旅程解锁", "可在利维坦的虫母议会更换出战虫母。"],
  manual: ["本次旅程永久掌握", "下场战斗可在英雄的主动技能页使用。"],
  auto: ["本次旅程永久掌握", "满足条件时自动施放。右键点击技能图标可切换自动施法。"],
  passive: ["本次旅程永久掌握", "下场战斗自动生效，可在被动技能页查看。"],
};

export function Training({ shop, initialPick = "", balance, busy, buy }: {
  initialPick?: string;
  shop: TrainingFrame; balance: number; busy: boolean; buy: (token: string) => Promise<unknown>;
}) {
  const [pick, setPick] = useState(initialPick);
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const lock = useRef(false);
  const requested = useRef(-1);
  const body = useRef<HTMLDivElement>(null);
  const [sending, setSending] = useState(false);
  const blocked = busy || sending;
  const { rows, extras = [] } = shop;
  const selected = rows.find(r => r.id === pick) ?? extras.find(r => r.id === pick) ?? rows[0] ?? extras[0];
  useEffect(() => {
    // 议会可直接跳到补给区最后一项。单栏布局中详情在商品列表上方。
    if (!pick || selected?.id !== pick) return;
    const details = body.current?.querySelector<HTMLElement>(".ht-side");
    if (details) details.scrollTop = 0;
    if (window.innerWidth <= 620) {
      details?.scrollIntoView?.({ block: "start" });
    } else if (pick === initialPick) {
      body.current?.querySelector<HTMLElement>('.ht-entry[aria-pressed="true"]')?.scrollIntoView?.({ block: "nearest" });
    }
  }, [pick, selected?.id, initialPick]);
  useEffect(() => {
    if (lock.current && shop.revision === requested.current) setMessage("操作未生效，已刷新当前配置");
    lock.current = false;
    setSending(false);
    setConfirm("");
  }, [shop]);
  useEffect(() => {
    if (!sending) return;
    const t = window.setTimeout(() => {
      lock.current = false;
      setSending(false);
      setMessage("请刷新设施，确认交易结果");
    }, 5000);
    return () => window.clearTimeout(t);
  }, [sending]);
  const act = (token: string, notice: string) => {
    if (!token || busy || lock.current) return;
    requested.current = shop.revision;
    lock.current = true;
    setSending(true);
    setMessage(notice);
    setConfirm("");
    void buy(token).catch(() => {
      lock.current = false;
      setSending(false);
      setMessage("连接中断，请检查交易结果");
    });
  };
  const select = (id: string) => {
    setPick(id);
    setConfirm("");
    setMessage("");
  };

  return <Stack className="ht">
    <div className="ht-body" ref={body}>
      <div className="ht-list" key={shop.cycle}>
        <SectionHeader title="本层技能" sub="每层刷新 4 项" />
        {rows.length ? <OfferGrid rows={rows} selected={selected} select={select} />
          : <EmptyState text="当前没有可供学习的技能" />}
        {extras.length > 0 && <>
          <SectionHeader title="虫群补给" sub="虫母与消耗品 · 每层最多 4 项" />
          <OfferGrid rows={extras} selected={selected} select={select} />
        </>}
        <div className="ht-line">
          <small>本层兑换后不补货。商品与属性加点共用点数，重置属性不返还兑换支出。</small>
          <Chip tone="gold">{busy ? "战斗中暂停兑换" : "本店已用 " + shop.spent + " 点"}</Chip>
        </div>
      </div>
      {selected && <Plate tone="raised" className="ht-side">
        <Reveal key={selected.id}><Stack>
          <div className="ht-head">
            <ItemIcon icon={selected.icon} quality={quality(selected)} size={58} />
            <b>{selected.name}</b>
            <Chip tone="accent">{pages[selected.category]}</Chip>
          </div>
          <div className="ht-copy">{selected.description}</div>
          <SectionHeader title={descriptions[selected.category][0]}
            sub={selected.source === "extra" ? rankName(selected.quality) : selected.level + " 级"} />
          <small>{descriptions[selected.category][1]}</small>
          {!selected.owned && <div className="ht-line">
            <span>{balance >= selected.price ? "兑换后剩余" : "点数不足"}</span>
            <strong>{balance >= selected.price ? balance - selected.price : "还缺 " + (selected.price - balance)} 点</strong>
          </div>}
          <Button block variant="primary" disabled={blocked || !selected.token}
            onClick={() => confirm === selected.id ? act(selected.token, selected.name + " · 已兑换") : setConfirm(selected.id)}>
            {selected.status || ((confirm === selected.id ? "确认支出 " : "兑换 · ") + selected.price + " 点")}
          </Button>
          {selected.undo && <Button disabled={blocked} onClick={() => confirm === "undo" ? act(selected.undo!, "已撤销兑换") : setConfirm("undo")}>
            {confirm === "undo" ? "确认撤销并返还 " + selected.price + " 点" : "撤销本次整备购买"}
          </Button>}
          {confirm && <Button onClick={() => setConfirm("")}>取消</Button>}
        </Stack></Reveal>
        <div role="status" aria-live="polite" className="ht-notice">{sending ? "正在同步…" : message}</div>
      </Plate>}
    </div>
  </Stack>;
}
