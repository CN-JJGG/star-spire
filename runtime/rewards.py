"""Adapt persisted AP reward queues to one-use desktop choices."""
from secrets import token_hex
from slay_performance import ui_read
import slay_battle_supplies as supplies
import slay_initial_relics as initial
import slay_adventure_gear as gear

def card_fields(s,ctx,name):
    from slay_checkpoint_cards import card_icon
    from slay_item_quality import grade,QUALITIES
    from slay_zhcn import tr
    q=grade(s,name)
    return dict(icon=str(card_icon(s,name)),quality=q,rarity=QUALITIES[q][1],
                color=QUALITIES[q][2],group=tr(s.shop_category_for_item(name,ctx)))


def pending_summary(s,ctx):
    """(signature, count) of every unclaimed reward, without building a frame.

    Each entry is derived from persisted state, so recomputing it can neither
    lose a reward nor duplicate one, and the signature only changes when a
    queue is claimed, rerolled, or a new victory adds to it.
    """
    if not s.enabled(ctx) or not s.state_ready(ctx):
        return (), 0
    queue = tuple(supplies.pending(s, ctx))
    from slay_checkpoint_cards import rows, reconcile
    reconcile(s, ctx)
    cards = tuple(sorted(str(row.get("loc")) for row in rows(s, ctx).values() if not row.get("picked")))
    from slay_mengsk_statecraft import enabled as mengsk_enabled
    mengsk = ()
    if mengsk_enabled(ctx):
        from slay_mengsk_statecraft import state as mengsk_state, sync_progression
        # The Government / Policy / Floor Event picks are queued by the same sync
        # that snapshot() runs, so surface them here as well.
        sync_progression(s, ctx, persist=True)
        data = mengsk_state(s, ctx)
        mengsk = (tuple(data.get("pending_gov_acts") or ()),
                  tuple(int(row.get("index", -1)) for row in data.get("pending_policy_drafts") or ()),
                  tuple(data.get("pending_events") or ()))
    drafts=tuple(cantina_drafts(s,ctx))
    relics = tuple((r["relic"], tuple(map(tuple, r["options"])))
                   for r in initial.pending(s,ctx)) if gear.enabled(ctx) else ()
    signatures = (queue, cards, mengsk, drafts, relics)
    return signatures, len(queue) + len(relics) + len(cards) + len(drafts) + sum(len(part) for part in mengsk)


def cantina_drafts(s,ctx):
    from slay_expedition import records
    from slay_raynor_bounty import enabled
    if not enabled(ctx):return {}
    return records(s,ctx).get('battle_supplies',{}).get('cantina_drafts',{})


class RewardQueue:
    def __init__(self, rules, ctx):
        self.rules = rules
        self.ctx = ctx
        self.actions = {}
        self._shown = None

    def pending(self):
        return pending_summary(self.rules, self.ctx)

    def offer(self, replay=False, signature=None):
        """Choices to surface: once per new queue, or again when replay is asked.

        A victory unlocks the next node on its own; this frame is a convenience,
        so the caller is never required to claim before touching the route.
        """
        if signature is None:
            signature, _ = self.pending()
        if not replay and signature == self._shown:
            return None
        self._shown = signature
        return self.snapshot() if any(signature) else None

    def dismiss(self, signature=None):
        """Mark the queued rewards as already surfaced so they stay optional."""
        self._shown, _ = self.pending() if signature is None else (signature, 0)

    @ui_read
    def snapshot(self):
        s, ctx = self.rules, self.ctx
        self.actions.clear()
        choices = []

        def add(title, description, callback, *args):
            key = token_hex(12)
            choices.append(dict(id=key,title=title,description=description))
            self.actions[key] = callback, args

        from slay_checkpoint_cards import active,charges,is_technology,reconcile,resolve
        from slay_zhcn import tr
        card_picker=False
        unit_picker=False
        refresh=None
        def decorate(name):
            choices[-1].update(card_fields(s,ctx,name))

        reconcile(s,ctx)
        row=active(s,ctx)
        if row:
            drops=[]
            mid=row.get("mid")
            if row.get("victory") and mid in supplies.pending(s,ctx):
                loot=supplies.offers(s,ctx,mid)
                from inventory import item_visuals
                for kind,prefix,label in (("potion",gear.POTION,"消耗品"),("relic",gear.RELIC,"遗物")):
                    effect=loot.get(kind)
                    if not effect:continue
                    key=token_hex(12);self.actions[key]=(supplies.discard_drop,(s,ctx,mid,kind,effect))
                    item_id=prefix+effect
                    drops.append(dict(id=key,title=gear.title(s,item_id),kind=label,description=gear.effect_description(s,item_id),
                                      **item_visuals(s,item_id)))
            for i,name in enumerate(row["cards"]):
                add(tr(s.shop_entry_display_name(name)),tr(s.shop_entry_description(name)),resolve,s,ctx,row,i+1)
                decorate(name)
            count=charges(s,ctx)
            key=token_hex(12)
            if count:self.actions[key]=(resolve,(s,ctx,row,5))
            return dict(mission=0,title=(("基因抽取" if row.get("victory") else "器官抽取") if __import__("slay_dehaka_genetics").enabled(ctx) else "科技抽取"),layout="cards",unit=False,options=choices,command="reward",
                        refresh=dict(id=key,count=count),drops=drops)

        def item(name, callback, *args):
            add(s.shop_entry_display_name(name),s.shop_entry_description(name),callback,*args)

        if gear.enabled(ctx) and initial.pending(s,ctx):
            row = initial.pending(s,ctx)[0]
            title = gear.title(s,gear.RELIC+row["relic"])
            from slay_balance import unit
            groups=row["options"]
            unit_picker=row["relic"] in ("vajra","smooth_stone",initial.PREFIX+"heavy_tablet",initial.PREFIX+"scroll_case") or all(group and all(unit(s,n) for n in group) for group in groups)
            card_picker=bool(groups)
            if row.get('kh') and groups and groups[0][0].startswith('relic::'):title="遗物抽取"
            elif unit_picker:title="部队招募"
            elif all(is_technology(s,ctx,n) for group in groups for n in group):title="科技抽取"
            for i,names in enumerate(groups):
                add(" ＋ ".join(tr(s.shop_entry_display_name(n)) for n in names),
                    "\n".join(tr(s.shop_entry_description(n)) for n in names),initial.choose_pending,s,ctx,i)
                decorate(names[0])
                choices[-1]["unit"] = unit_picker
        else:
            drafts=cantina_drafts(s,ctx)
            if drafts:
                from slay_raynor_bar import claim_draft,DROPS,CONTACTS
                from slay_item_quality import QUALITIES
                from inventory import item_visuals
                key=next(iter(drafts))
                for code in drafts[key]:
                    contact,q,_,_,_=DROPS[code]
                    name=gear.POTION+'tactical_'+str(code)
                    add(gear.title(s,name),gear.effect_description(s,name),claim_draft,s,ctx,key,code)
                    choices[-1].update(item_visuals(s,name))
                    choices[-1].update(group=CONTACTS[contact],quality=q,rarity=QUALITIES[q][1],color=QUALITIES[q][2])
                title="朋友的支援" + (" · 支援栏已满，领取后暂存" if len(gear.gear(s,ctx)['support'])>=6 else "")
                return dict(mission=0,title=title,options=choices,command="reward",layout="cards",unit=False,refresh=None)
            remaining = supplies.pending(s,ctx)
            if not remaining:
                ms_offer = __import__("slay_mengsk_statecraft").pending_reward_offer(s, ctx, self.actions)
                if ms_offer:
                    return ms_offer
                return None
            mid = remaining[0]
            reward = supplies.offers(s,ctx,mid)
            title = "战后军需补给"
            if reward.get("recruiter") and reward["items"]:
                title = "部队招募" if reward["recruit_kind"]=="unit" else "单位科技"
            card_picker=bool(reward["items"])
            unit_picker=reward.get("recruit_kind")=="unit" or not reward.get("recruiter")
            if card_picker and reward.get("recruit_kind")=="technology":title="科技抽取"
            if reward.get("dehaka"):title="基因抽取";unit_picker=False
            for name in reward["items"]:
                if reward.get("recruiter"):
                    from slay_commanders import RECRUIT_LABELS
                    from slay_zhcn import tr
                    add(RECRUIT_LABELS.get(name,tr(s.shop_entry_display_name(name))),tr(s.shop_entry_description(name)),supplies.claim,s,ctx,mid,name)
                else:item(name,supplies.claim,s,ctx,mid,name)
                decorate(name)
            if not choices:
                add("完成结算","领取本场战斗的结算奖励。",supplies.claim,s,ctx,mid,None)
            if reward["items"] and not reward.get("dehaka") and (remaining_refresh:=supplies.remaining_rerolls(s,ctx,reward)):
                key=token_hex(12)
                self.actions[key]=supplies.reroll,(s,ctx,mid)
                refresh=dict(id=key,count=remaining_refresh)
        return dict(mission=0,title=title,options=choices,command="reward",layout="cards" if card_picker else "list",unit=unit_picker,refresh=refresh)

    def submit(self, token):
        action = self.actions.get(token)
        if action is None:
            return False
        self.actions.clear()
        callback, args = action
        accepted = callback(*args)
        if accepted:
            # Rerolls and individual drops keep the same mission/location signature.
            self._shown = None
        return accepted
