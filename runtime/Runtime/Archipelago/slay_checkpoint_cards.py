"""Persistent technology draws keyed by the checkpoint that earned each offer."""
import random
import time
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from urllib.parse import unquote, urlsplit

from slay_expedition import transaction
from slay_commanders import facility_catalog, panel_skill_available, recruitment_id
from slay_shop_stock import owned_technology_pool, technology_bucket
from slay_zhcn import tr


def ledger(s, ctx):
    return s.state(ctx).setdefault("rooms",{}).setdefault("checkpoint_cards", {"missions": {}, "spent": 0, "serial": 0})


def charges(s, ctx):
    wins = 0
    from slay_overmind import has,records
    if has(s,ctx,"chaos"):
        wins+=max(0,s.victory_count(ctx)-records(s,ctx).get("chaos_initial_wins",0))
    bonus = int(ledger(s, ctx).get("bonus_charges", 0))
    return max(0, 3 + wins + bonus - ledger(s, ctx)["spent"])


def primal(ctx):
    from slay_dehaka_genetics import enabled
    return enabled(ctx)


def pool(s, ctx, victory=False):
    if primal(ctx):
        from slay_dehaka_genetics import catalog
        return [row['item'] for row in catalog()['modules'] if row['kind']==('gene' if victory else 'organ')]
    from slay_performance import read_scope
    from slay_shop_stock import stock_scope
    with read_scope(ctx),stock_scope(ctx):
        return eligible_cards(s,ctx)


def mercenary_unit(s, name):
    from slay_commanders import BROOD_WAR_MERCS
    from slay_stukov_culture import mercenaries
    return name in BROOD_WAR_MERCS or name in mercenaries() or s._is_mercenary_unit(name)


def eligible_cards(s, ctx):
    from slay_mengsk import ITEMS, SUPPLY_BUNKER
    from slay_hero_level_caps import research_cap, research_maxed
    from slay_hero_level_caps import level_items
    from slay_commanders import kerrigan_build
    table = s._item_table()
    counts = s._logic_owned_item_counts(ctx)
    owned = s._owned_unlock_names(ctx, counts)
    races = set(ctx.slay_config.get("races", []))
    cid = recruitment_id(ctx.slay_config)
    normal = (name for name in s.shop_candidates(ctx,counts,owned,table) if (name in s.COLOSSUS_TECH or (name in table and not s._is_deprecated_item(name,table[name])))
              and technology_bucket(s,ctx,name,table,owned,races))
    names = owned_technology_pool(s,ctx,normal,table,owned) | {n for n in facility_catalog(s,cid) if not n.startswith("potion::")}
    levels=level_items(s,cid) if cid in ("kerrigan","stukov") else {}
    if cid=="stukov":names.difference_update(__import__("slay_stukov_culture").CULTURES)
    result=[]
    names.discard(SUPPLY_BUNKER)
    from slay_unit_removal import orphaned_technology
    for name in sorted(names):
        if mercenary_unit(s,name) or orphaned_technology(s,ctx,name):continue
        if not panel_skill_available(s,ctx,name):continue
        if cid=="stukov":
            from slay_stukov_hero import specs
            row=specs().get(name)
            if row and kerrigan_build(s,ctx,cid)[0]<row.get("required_level",0):continue
        if name in levels and kerrigan_build(s,ctx,cid)[0]>=__import__("slay_overmind").level_cap(s,ctx,cid):continue
        if research_maxed(s,ctx,name,counts):continue
        cap=(research_cap(s,name,ctx) if research_cap(s,name,ctx) is not None else
             255 if name in (*s.KERRIGAN_CUSTOM_ITEMS,*s.SPEAR_CUSTOM_ITEMS) else
             (s._duplicate_owned_cap(name,table[name]) or 1) if name in table else 1)
        from slay_meta_tech import TECH
        if name in TECH:cap=TECH[name][3]
        count=counts.get(name,0)
        if name in s.COLOSSUS_TECH:
            count=max(count,s.purchased_count(ctx,name))
        if name in ITEMS:
            cap=s._duplicate_owned_cap(name,table.get(name))
            count=max(count,s.purchased_count(ctx,name))
        if count<cap:result.append(name)
    return result


def card_icon(s,name):
    from slay_assets_resolver import local_item_icon
    return Path(local_item_icon(name,str(s.shop_entry_icon(name) or "")))

def draw(s,ctx,row,names):
    data=ledger(s,ctx)
    data["serial"]+=1
    serial=data["serial"]
    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:{row['loc']}:{serial}")
    from slay_item_quality import grade
    tiers={q:[] for q in range(1,6)}
    for name in names:tiers[grade(s,name)].append(name)
    picks=[]
    from slay_meta_tech import EXTRA_OPTION,active_level
    count=2 if ctx.slay_config.get("nightmare") else 3+active_level(s,ctx,EXTRA_OPTION)
    for _ in range(min(count,len(names))):
        q=row.get("base",1)
        while q<5 and rng.randrange((6 if primal(ctx) else 24) if q==4 else 4)==0:q+=1
        # The donor steps down when the rolled tier is exhausted.
        q=next((i for i in range(q,0,-1) if tiers[i]),None) or next(i for i in tiers if tiers[i])
        bucket=tiers[q]
        fresh=[n for n in bucket if n not in row.get("cards",())]
        chosen=rng.choice(fresh or bucket);bucket.remove(chosen);picks.append(chosen)
    row.update(token=serial,cards=picks)

def rows(s,ctx):
    return s.state(ctx).get("rooms",{}).get("checkpoint_cards",{}).get("missions",{})

def live_row(s,ctx,loc):
    data=rows(s,ctx)
    return data.get(str(loc)) or next((r for r in data.values() if r["loc"]==loc),None)

def victory_location(mid,loc):
    from worlds.sc2.client import get_location_id
    return loc==get_location_id(mid,0)

def exhaust(s,ctx,row):
    """Settle an already reserved expedition draw once, even if it was queued."""
    from slay_expedition import checkpoint_credits, checkpoint_payout, enabled, records
    row['picked']='@exhausted'
    if not enabled(ctx) or primal(ctx):return
    ledger=records(s,ctx).get('checkpoints',{})
    key=f"{row['mid']}:{row['loc']}"
    if ledger.get(key)!={'kind':'cards'}:return
    payout=checkpoint_payout(ctx,checkpoint_credits(ctx))
    ledger[key]=payout
    rooms=s.state(ctx)['rooms']
    rooms['credit_bonus']=int(rooms.get('credit_bonus',0))+payout['amount']

def active(s,ctx,in_battle=False,victory_mid=None,mission_id=None):
    from slay_hero_level_caps import available
    from slay_mengsk import SUPPLY_BUNKER
    pools = {}
    for candidate in list(rows(s,ctx).values()):
        loc=candidate["loc"]
        if candidate.get("picked"):continue
        if mission_id is not None and candidate.get("mid") != mission_id:continue
        if in_battle and (candidate.get("postbattle") or (candidate.get("victory") and candidate.get("mid") != victory_mid)):continue
        cards=candidate.get("cards",())
        capped=bool(cards) and not primal(ctx) and len(available(s,ctx,cards)) != len(cards)
        if cards and not primal(ctx) and any(mercenary_unit(s,n) for n in cards):
            capped=True  # Redeal old, unclaimed unit offers without spending a reroll.
        if cards and primal(ctx):
            victory = bool(candidate.get("victory"))
            if victory not in pools:
                pools[victory] = set(pool(s,ctx,victory))
            capped = len(set(cards)) != len(cards) or not set(cards).issubset(pools[victory])
        if capped or candidate.get("pending_deal") or SUPPLY_BUNKER in candidate.get("cards",()) or any(not panel_skill_available(s,ctx,n) for n in candidate.get("cards",())):
            def deal():
                names=pool(s,ctx,candidate.get("victory",False))
                row=live_row(s,ctx,loc)
                row.pop("pending_deal",None)
                if names:draw(s,ctx,row,names)
                else:exhaust(s,ctx,row)
            transaction(s,ctx,deal)
        row=live_row(s,ctx,loc)
        if row.get("cards") and not row.get("picked"):return row
    return None

def was_reserved(s,ctx,loc):
    data=rows(s,ctx)
    return str(loc) in data or any(r["loc"]==loc for key,r in data.items() if key.isdigit() and int(key)!=r["loc"])

def is_technology(s,ctx,name):
    if not name or mercenary_unit(s,name):return False
    from slay_balance import unit
    from slay_expedition import UNIT_CATEGORIES, REWARD_CATEGORIES
    from slay_commanders import facility_exclusive
    from slay_legendary_research import ROWS
    if name in s.COLOSSUS_TECH or name in ROWS or name in s.FIVE_X_GENERIC_UPGRADE_ITEMS:return True
    data=s._item_table().get(name)
    if data is not None and data.type.display_name not in {
        "Armory","Mutation","Forge","War Council","Upgrade","Progressive Upgrade","Laboratory",
        "Evolution Pit","Nova Gear","Ability","Solarite Core","Level","Spear of Adun","Strain","Primal Form"
    }:return False
    category=s.shop_category_for_item(name,ctx)
    return not unit(s,name) and (category in REWARD_CATEGORIES-UNIT_CATEGORIES or facility_exclusive(s,name) or
            name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS)

def standard_technology(s,ctx,loc):
    from worlds.sc2.item.item_tables import lookup_id_to_name
    info=getattr(ctx,"locations_info",{}).get(loc)
    if info is None or info.player!=ctx.slot or s._is_credit_replacement_location(ctx,loc):return False
    return is_technology(s,ctx,lookup_id_to_name.get(info.item))

def standard_checks(s,ctx,mid,locations):
    if not primal(ctx) and not recruitment_id(ctx.slay_config):return
    for loc in locations:
        if loc in ctx.checked_locations or loc not in ctx.locations_for_mission_id(mid):continue
        if victory_location(mid,loc) or standard_technology(s,ctx,loc):reserve(s,ctx,mid,loc)
        elif loc not in ctx.locations_info and not s._is_credit_replacement_location(ctx,loc):
            waiting=ledger(s,ctx).setdefault("unscouted",{})
            if str(loc) not in waiting:
                transaction(s,ctx,lambda:waiting.update({str(loc):mid}))

def reconcile(s,ctx):
    waiting=s.state(ctx).get("rooms",{}).get("checkpoint_cards",{}).get("unscouted",{})
    for key,mid in list(waiting.items()):
        loc=int(key)
        if loc not in getattr(ctx,"locations_info",{}):continue
        def claim():
            if victory_location(mid,loc) or standard_technology(s,ctx,loc):reserve(s,ctx,mid,loc,within_transaction=True)
            ledger(s,ctx).get("unscouted",{}).pop(key,None)
        transaction(s,ctx,claim)


def limit_reached(s,ctx,mid):
    cfg=ctx.slay_config
    limit=int(cfg.get("tech_draw_limit",2 if cfg.get("difficulty_preset")==4 else 3))
    return sum(row.get("mid")==mid for row in rows(s,ctx).values()) >= limit

def reserve(s,ctx,mid,loc,within_transaction=False):
    if not primal(ctx) and recruitment_id(ctx.slay_config) is None:return False
    key=str(loc)
    if was_reserved(s,ctx,loc):return True
    if limit_reached(s,ctx,mid):return False
    names=pool(s,ctx,victory_location(mid,loc))
    if not names:return False
    def action():
        data=ledger(s,ctx)
        node=s.node(ctx,mid) or {}
        elevated=node.get("high_risk") or node.get("boss") or node.get("act")==4 or s.mission_is_difficulty_outlier(ctx,mid)
        row={"loc":loc,"mid":mid,"victory":victory_location(mid,loc),"base":2 if elevated else 1}
        if any(not prior.get("picked") for prior in data["missions"].values()):
            row["pending_deal"]=True
        else:draw(s,ctx,row,names)
        data["missions"][key]=row
    if within_transaction:action()
    else:transaction(s,ctx,action)
    return True


def resolve(s,ctx,offered,choice):
    from slay_features import award
    loc,token=offered["loc"],offered["token"]
    def act():
        row=live_row(s,ctx,loc)
        if not row or row.get("picked") or row.get("token")!=token:return False
        names=pool(s,ctx,row.get("victory",False))
        if not names:
            exhaust(s,ctx,row)
            return True
        if choice==5:
            if charges(s,ctx)<1:return False
            # Keep rarity rolls, favoring different candidates wherever the tier permits.
            ledger(s,ctx)["spent"]+=1
            __import__('slay_relic_expansion').rerolled(s,ctx)
            reroll_pool = names
            if __import__("slay_relic_expansion").owned(s, ctx, "bookmark"):
                from slay_item_quality import grade
                upgraded = [n for n in names if grade(s, n) >= 2]
                if upgraded:
                    reroll_pool = upgraded
            draw(s,ctx,row,reroll_pool)
        elif 1<=choice<=len(row["cards"]):
            name=row["cards"][choice-1]
            if name not in names:
                draw(s,ctx,row,names)
            else:
                if primal(ctx):
                    from slay_dehaka_genetics import MODULE_PREFIX,acquire
                    ok,_=acquire(s,ctx,name[len(MODULE_PREFIX):],"checkpoint")
                    if not ok:return False
                    if __import__("slay_relic_expansion").owned(s,ctx,"encyclopedia"):
                        rooms=s.state(ctx).setdefault("rooms",{})
                        rooms["credit_bonus"]=int(rooms.get("credit_bonus",0))+100
                else:
                    award(s,ctx,[name])
                    __import__("slay_overmind").free_tech(s,ctx,loc,name)
                    if __import__("slay_relic_expansion").owned(s,ctx,"encyclopedia"):
                        from slay_balance import related
                        from slay_relic_expansion import units as owned_units
                        table=s._item_table()
                        if name in table and related(s,name,set(owned_units(s,ctx))):
                            cap=int(s._duplicate_owned_cap(name,table[name]) or 1)
                            __import__("slay_performance").invalidate(ctx)
                            cur=int(s._logic_owned_item_counts(ctx).get(name,0))
                            if cap>1 and cur<cap:
                                award(s,ctx,[name])
                            else:
                                rooms=s.state(ctx).setdefault("rooms",{})
                                rooms["credit_bonus"]=int(rooms.get("credit_bonus",0))+100
                live_row(s,ctx,loc)["picked"]=name
                if row.get("victory") and not row.get("postbattle"):
                    from slay_battle_supplies import finish_victory_draw
                    if primal(ctx):
                        from slay_expedition import records
                        supplies=records(s,ctx).setdefault("battle_supplies",{"claimed":[],"offers":{}})
                        claimed=supplies.setdefault("claimed",[])
                        if row["mid"] not in claimed:claimed.append(row["mid"])
                        if __import__("slay_overmind").has(s,ctx,"sequence"):
                            for index,gene in enumerate((False,True)):
                                if limit_reached(s,ctx,row["mid"]):break
                                bonus_loc=-2*loc-index-1
                                ledger(s,ctx)["missions"].setdefault(str(bonus_loc),dict(loc=bonus_loc,
                                    mid=row["mid"],victory=gene,postbattle=True,base=row.get("base",1),pending_deal=True))
                        supplies.setdefault("history",{})[str(row["mid"])]=dict(item=name,gene_copies=1,dehaka=True)
                    else:finish_victory_draw(s,ctx,row["mid"])
        else:return False
        return True
    return transaction(s,ctx,act)


def _selection(controller):
    if controller is None:
        return 0, 0
    # ST_Signal mirrors a transaction in the maxima. Ignore mutable vitals
    # even for an idle card (a shield refill must never buy a reroll).
    energy_max = int(getattr(controller, "energy_max", 0))
    shield_max = int(getattr(controller, "shield_max", 0))
    if energy_max >= 4096 and 16 <= shield_max <= 22:
        return energy_max - 4096, shield_max - 16
    return int(controller.energy), int(controller.shield)  # older cached maps


def _tick_commands(bot,s,controller,victory_mid=None,mission_id=None):
    ctx=bot.ctx
    commands=[]
    if not primal(ctx) and not recruitment_id(getattr(ctx,"slay_config",{})):return 0, commands
    reconcile(s,ctx)
    row=active(s,ctx,in_battle=True,victory_mid=victory_mid,mission_id=mission_id)
    sent=getattr(bot,"slay_card_sent",0)
    request, choice = _selection(controller)
    if row and request == row["token"] and choice == 6:
        # Real-time timeout on the map. The unclaimed offer stays available
        # to the post-battle screen, without keeping the fast poll alive.
        def defer():
            current = live_row(s, ctx, row["loc"])
            if current and not current.get("picked") and current.get("token") == request:
                current["postbattle"] = True
        transaction(s, ctx, defer)
        row = active(s, ctx, in_battle=True, victory_mid=victory_mid, mission_id=mission_id)
    elif row and request == row["token"] and 1 <= choice <= 5:
        if not resolve(s,ctx,row,choice):
            # The map disables its buttons after sending the choice. Redisplay
            # any still-valid offer so a rejected click can be retried.
            sent=-1
        row=active(s,ctx,in_battle=True,victory_mid=victory_mid,mission_id=mission_id)
    token=row["token"] if row else 0
    if sent==token:
        # The previous reply may have been lost at a map transition. Do not
        # resolve a stale token against a later offer or repeat its charge.
        # On reconnect a deferred screen may already be closed locally.
        # Acknowledge its timeout to clear the controller, never redisplay
        # or defer a different offer on the strength of a stale timeout.
        needs_close = token == 0 and choice == 6
        if not request or request == token or not (1 <= choice <= 5 or needs_close):
            return token, commands
        now = time.monotonic()
        if now < getattr(bot, "slay_card_retry_after", 0):
            return token, commands
    if not row:
        commands.append("?STclose")
    else:
        from slay_item_quality import grade, QUALITIES
        commands.append("?STbegin")
        for i,name in enumerate(row["cards"]):
            quality=grade(s,name)
            from slay_assets_resolver import card_texture_key
            icon=card_texture_key(card_icon(s,name))
            fields=[tr(s.shop_entry_display_name(name)),tr(s.shop_entry_description(name)),
                    QUALITIES[quality][1],(("基因" if row.get("victory") else "器官") if primal(ctx) else tr(s.shop_category_for_item(name,ctx))),icon,str(quality),QUALITIES[quality][2]]
            for k,value in enumerate(fields):
                if k == 1 and primal(ctx):
                    from html import escape
                    value="<n/>".join(escape(" ".join(line.split()),quote=False) for line in str(value).splitlines() if line.strip())
                else:
                    value=" ".join(str(value).split())
                for offset in range(0,len(value),40):
                    commands.append(f"?STfield {i} {k} "+value[offset:offset+40])
        commands.append(f"?STshow {token} {charges(s,ctx)}")
    return token, commands


async def tick(bot,s,controller,victory_mid=None,mission_id=None,attempt=None):
    # An empty queue needs no preview copy or scout/item merge. Always recheck
    # on this tick if a checkpoint was observed or a card must be dismissed.
    if attempt is not None and not getattr(bot, "slay_card_sent", 0) and not attempt.locations and not _selection(controller)[0]:
        cards = s.state(bot.ctx).get("rooms", {}).get("checkpoint_cards", {})
        if not cards.get("unscouted") and not any(
            not row.get("picked") and (mission_id is None or row.get("mid") == mission_id)
            for row in cards.get("missions", {}).values()
        ):
            return False
    if attempt is None:
        token, commands = _tick_commands(bot,s,controller,victory_mid,mission_id)
    else:
        with attempt.scope(s, bot.ctx):
            token, commands = _tick_commands(bot,s,controller,victory_mid,mission_id)
    for command in commands:
        await bot.chat_send(command)
    if commands:
        bot.slay_card_retry_after = time.monotonic() + 1.0
    bot.slay_card_sent=token
    return bool(token)
