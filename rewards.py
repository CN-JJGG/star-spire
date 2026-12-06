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
    group=tr(s.shop_category_for_item(name,ctx))
    return dict(icon=str(card_icon(s,name)),quality=q,rarity=QUALITIES[q][1],
                color=QUALITIES[q][2],group=group,badge=group)


class RewardQueue:
    def __init__(self, rules, ctx):
        self.rules = rules
        self.ctx = ctx
        self.actions = {}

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
            unit_picker=bool(groups) and all(group and all(unit(s,n) for n in group) for group in groups)
            card_picker=unit_picker or (bool(groups) and all(group and all(is_technology(s,ctx,n) for n in group) for group in groups))
            if card_picker:title="部队招募" if unit_picker else "科技抽取"
            for i,names in enumerate(groups):
                add(" ＋ ".join(tr(s.shop_entry_display_name(n)) for n in names),
                    "\n".join(tr(s.shop_entry_description(n)) for n in names),initial.choose_pending,s,ctx,i)
                if card_picker:decorate(names[0])
        else:
            remaining = supplies.pending(s,ctx)
            if not remaining:
                ms_offer = __import__("slay_mengsk_statecraft").pending_reward_offer(s, ctx, self.actions)
                if ms_offer:
                    for option in ms_offer.get("options", ()):
                        option.setdefault("badge", option.get("group",""))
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
            if reward["items"] and not reward.get("dehaka") and not reward.get("rerolled"):
                key=token_hex(12)
                self.actions[key]=supplies.reroll,(s,ctx,mid)
                refresh=dict(id=key,count=1)
        return dict(mission=0,title=title,options=choices,command="reward",layout="cards" if card_picker else "list",unit=unit_picker,refresh=refresh)

    def submit(self, token):
        action = self.actions.get(token)
        if action is None:
            return False
        self.actions.clear()
        callback, args = action
        return callback(*args)
