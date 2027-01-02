"""Adapt persisted AP reward queues to one-use desktop choices."""
from copy import deepcopy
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
        self._presented = None
        self._tokens = ()

    def _next_supply(self, queue):
        # A capped draw or an exhausted recruitment pool can leave a victory with
        # no selectable item. Retire only empty records, in order. Normal claim
        # still persists the receipt and queues Raynor's independent draft.
        s, ctx = self.rules, self.ctx
        for mid in queue:
            reward = supplies.offers(s, ctx, mid)
            if reward is None:
                continue
            drops = supplies.unclaimed_drops(s, ctx, mid, reward)
            if reward["items"] or drops:
                return mid, reward, drops
            if not supplies.claim(s, ctx, mid, None) or cantina_drafts(s, ctx):
                break
        return None, None, {}

    def pending(self, *, settle_empty=False):
        summary = pending_summary(self.rules, self.ctx)
        if settle_empty and summary[0]:
            queue, cards, _, drafts, relics = summary[0]
            if queue and not (cards or drafts or relics):
                mid, _, _ = self._next_supply(queue)
                if mid != queue[0]:
                    summary = pending_summary(self.rules, self.ctx)
        return summary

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
        # The route, shop and manual replay can request the same frame before
        # the click on its first copy arrives. Rebind callbacks to live rows,
        # but keep the visible tokens only for an identical unclaimed offer.
        frame = self._snapshot()
        if not frame:
            self._presented, self._tokens = None, ()
            return None
        buttons = [*frame["options"], *frame.get("drops", ())]
        if frame.get("refresh"):
            buttons.append(frame["refresh"])
        def identity(button):
            callback, args = self.actions.get(button["id"], (None, ()))
            return callback, deepcopy(args[2:]), {k:v for k,v in button.items() if k != "id"}
        presented = (frame["title"], frame.get("claimAll"), [identity(b) for b in buttons])
        if presented == self._presented and self.actions:
            for button, token in zip(buttons, self._tokens):
                action = self.actions.pop(button["id"], None)
                if action:
                    self.actions[token] = action
                button["id"] = token
        self._presented = presented
        self._tokens = tuple(b["id"] for b in buttons)
        return frame

    def _snapshot(self):
        s, ctx = self.rules, self.ctx
        self.actions.clear()
        choices = []
        drops = []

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

        def drop_cards(mid, loot, discard):
            from inventory import item_visuals
            from slay_item_quality import QUALITIES
            drops=[]
            for kind,prefix,label in (("potion",gear.POTION,"消耗品"),("relic",gear.RELIC,"遗物")):
                effect=loot.get(kind)
                if not effect:continue
                key=token_hex(12)
                self.actions[key]=(supplies.discard_drop,(s,ctx,mid,kind,effect)) if discard else (supplies.claim,(s,ctx,mid,None))
                item_id=prefix+effect
                card=dict(id=key,title=gear.title(s,item_id),description=gear.effect_description(s,item_id),
                          **item_visuals(s,item_id))
                if discard:
                    card["kind"]=label
                else:
                    q=card["quality"]
                    if kind=="potion" and not gear.consumable_room(s,ctx,effect):
                        label+=" · "+("支援栏已满，将消耗" if ctx.slay_config.get("nightmare") else "支援栏已满，将暂存")
                    card.update(group=label,rarity=QUALITIES[q][1],color=QUALITIES[q][2])
                drops.append(card)
            return drops

        reconcile(s,ctx)
        row=active(s,ctx)
        if row:
            drops=[]
            mid=row.get("mid")
            if row.get("victory") and mid in supplies.pending(s,ctx):
                reward=supplies.offers(s,ctx,mid)
                drops=drop_cards(mid,supplies.unclaimed_drops(s,ctx,mid,reward),True)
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
                    "\n".join(tr(s.shop_entry_description(n)) for n in names),initial.choose_pending,s,ctx,i,tuple(names))
                decorate(names[0])
                choices[-1]["unit"] = unit_picker
        else:
            drafts=cantina_drafts(s,ctx)
            if not drafts:
                mid,reward,loot=self._next_supply(supplies.pending(s,ctx))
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
            if reward is None:
                ms_offer = __import__("slay_mengsk_statecraft").pending_reward_offer(s, ctx, self.actions)
                if ms_offer:
                    return ms_offer
                return None
            title = "战后军需补给"
            if not reward["items"]:
                return dict(mission=0,title=title,options=drop_cards(mid,loot,False),command="reward",
                            layout="cards",unit=False,refresh=None,claimAll=True)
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
            if loot:
                # Drops accompany any recruit, even when there was no victory draw.
                drops=drop_cards(mid,loot,True)
            if reward["items"] and not reward.get("dehaka") and (remaining_refresh:=supplies.remaining_rerolls(s,ctx,reward)):
                key=token_hex(12)
                self.actions[key]=supplies.reroll,(s,ctx,mid)
                refresh=dict(id=key,count=remaining_refresh)
        frame=dict(mission=0,title=title,options=choices,command="reward",layout="cards" if card_picker else "list",unit=unit_picker,refresh=refresh)
        if drops:frame["drops"]=drops
        return frame

    def submit(self, token):
        if token not in self.actions:
            return False
        self.snapshot()  # Never apply a position from an obsolete card/draft.
        action = self.actions.get(token)
        if action is None:
            return False
        self.actions.clear()
        self._presented, self._tokens = None, ()
        callback, args = action
        accepted = callback(*args)
        if accepted:
            # Rerolls and individual drops keep the same mission/location signature.
            self._shown = None
        return accepted
