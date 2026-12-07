"""Commander facilities share save transactions with the expedition shop."""
import random
from secrets import token_hex
import slay_stukov_culture as cultures
from inventory import item_visuals
from slay_commanders import (FACTIONS, TRAITS, data, facility_catalog as catalog, kerrigan_build,
                             imperial_permissions, panel_skill_available, raynor_permissions, recruitment_id, unity)
from slay_expedition import transaction
from slay_hero_level_caps import level_items, research_cap, research_maxed
from slay_performance import read_scope
from slay_zhcn import tr


class Facility:
    def __init__(self, rules, ctx):
        self.rules, self.ctx = rules, ctx
        self.quotes = {}

    @property
    def commander(self):
        return "dehaka" if __import__("slay_dehaka_genetics").enabled(self.ctx) else recruitment_id(self.ctx.slay_config)

    def has_room(self, name, owned):
        s, c = self.rules, self.ctx
        if self.commander=="stukov" and name.startswith("potion::"):
            from slay_adventure_gear import consumable_room
            return consumable_room(s,c,name[8:])
        if self.commander == "dehaka":return s.can_buy_shop_item(c,name)
        if self.commander == "stukov":
            if name in cultures.mercenaries():return not owned.get(name,0)
            from slay_stukov_hero import specs
            row=specs().get(name)
            if not row:return False
            level=kerrigan_build(s,c,"stukov")[0]
            return (level>=row.get("required_level",0) and
                    (level<100 if row["kind"]=="level" else owned.get(name,0)<row["max_level"]))
        if self.commander == "mengsk":
            from slay_mengsk import SALVAGE, GUARD
            if name.startswith("potion::"):
                from slay_adventure_gear import gear
                return len(gear(s,c).get("support", [])) < 6
            if not panel_skill_available(s,c,name):return False
            if name == SALVAGE and not owned.get(GUARD,0):return False
            return max(owned.get(name,0),s.purchased_count(c,name)) < int(s._duplicate_owned_cap(name,s._item_table().get(name)) or 1)
        if name in level_items(s):
            return kerrigan_build(s,c)[0] < __import__("slay_overmind").level_cap(s,c,"kerrigan")
        if research_cap(s, name) is not None:
            return not research_maxed(s, c, name, owned)
        if name in s.SPEAR_CUSTOM_ITEMS:
            cap = 255
        else:
            item = s._item_table().get(name)
            cap = int(s._duplicate_owned_cap(name,item) or 1) if item else 1
        return owned.get(name, 0) < cap

    def stock(self):
        s, c = self.rules, self.ctx
        ledger = data(s, c).setdefault("facility", {})
        cycle = s.victory_count(c)
        if ledger.get("cycle") != cycle or ledger.get("commander") != self.commander:
            owned = s._logic_owned_item_counts(c)
            pool = [n for n in (__import__("slay_dehaka_shop").rows() if self.commander=="dehaka" else catalog(s,self.commander)) if n.startswith("potion::") or self.has_room(n,owned)]
            rng = random.Random(f"{c.slay_config.get('run_seed')}:{self.commander}:facility:{cycle}")
            base_slots = 4 if self.commander=="stukov" else 3
            if __import__("slay_relic_expansion").owned(s, c, "express_seal"):
                base_slots += 1
            ledger.update(cycle=cycle, commander=self.commander, offers=rng.sample(pool,min(base_slots,len(pool))), sold=[])
            s._persist_state(c)
        elif self.commander == "mengsk":
            # Repair only stale prerequisite offers carried over from an older save.
            offers = ledger["offers"]
            invalid = [name for name in offers if not panel_skill_available(s,c,name)]
            if invalid:
                owned=s._logic_owned_item_counts(c)
                pool=[n for n in catalog(s,self.commander) if n not in offers and (n.startswith("potion::") or self.has_room(n,owned))]
                rng=random.Random(f"{c.slay_config.get('run_seed')}:{cycle}:imperial-prerequisites")
                rng.shuffle(pool)
                ledger["offers"]=[n for name in offers for n in ([name] if name not in invalid else [pool.pop()] if pool else [])]
                s._persist_state(c)
        return ledger

    def quote_row(self, name, price, allowed, status, cycle):
        s = self.rules
        token = token_hex(12)
        if allowed:self.quotes[token] = (name, cycle, price)
        return dict(name=tr(s.shop_entry_display_name(name)), description=tr(s.shop_entry_description(name)),
                    price=price, eligible=allowed, status=status, token=token, **item_visuals(s,name))

    def snapshot(self):
        s,c = self.rules,self.ctx
        self.quotes.clear()
        with read_scope(c):
            ledger = self.stock()
            wallet, owned = s.credits(c), s._logic_owned_item_counts(c)
            floor = __import__("slay_mengsk_statecraft").credit_floor(s, c)
            def can_afford(cost): return wallet - cost >= floor
            cycle = ledger["cycle"]
            result = dict(commander=self.commander, credits=wallet, creditFloor=floor, permissions=[], offers=[])
            if self.commander == "dehaka":
                from slay_dehaka_management import ITEM
                fee=s.price_for_item(ITEM,c)
                available=self.has_room(ITEM,owned)
                result["services"]=[self.quote_row(ITEM,fee,available and can_afford(fee),"购买" if available and can_afford(fee) else "军费不足" if not can_afford(fee) else "容量已满",cycle)]
            if self.commander == "raynor":
                for name in sorted(raynor_permissions(s)):
                    bases = [n for n, mercs in s.MERCENARY_BASE_UNIT_EQUIVALENTS.items() if name in mercs]
                    present = any(owned.get(n,0) > 0 for n in bases)
                    status = ("已解锁" if owned.get(name,0) else
                              ("解锁权限" if can_afford(400) else "军费不足") if present else "需要 " + " / ".join(map(tr,bases)))
                    result["permissions"].append(self.quote_row(name,400,present and not owned.get(name) and can_afford(400),status,cycle))
                try:
                    result["bounty"] = __import__("slay_raynor_bounty").snapshot(s, c)
                except Exception:
                    result["bounty"] = None
            if self.commander == "mengsk":
                perm_fee = __import__("slay_mengsk_statecraft").royal_permission_price(s, c)
                for name, base in imperial_permissions().items():
                    present, unlocked = bool(owned.get(base)), bool(owned.get(name))
                    status = "已解锁" if unlocked else "需要 " + tr(s.shop_entry_display_name(base)) if not present else "军费不足" if not can_afford(perm_fee) else "解锁权限"
                    result["permissions"].append(self.quote_row(name,perm_fee,present and not unlocked and can_afford(perm_fee),status,cycle))
            if self.commander == "stukov":
                # 来源：slay_stukov_culture.py:42-47 status（used/capacity/fee）；
                #       slay_stukov.py:42-65 bonuses（enabled/terran/zerg/infested）；
                #       文化行由 slay_stukov_culture.py:13-20 CULTURES 逐项经 quote_row。
                from slay_stukov import bonuses
                counts,used,capacity,fee=cultures.status(s,c)
                result.update(used=used,capacity=capacity,fee=fee,bonuses=bonuses(s,c),cultures=[])
                for target,base in cultures.CULTURES.items():
                    status=("已培养" if counts.get(target) else "需要"+tr(s.shop_entry_display_name(base)) if not counts.get(base)
                            else "感染点数不足" if used>=capacity else "军费不足" if not can_afford(fee) else "感染")
                    result["cultures"].append(self.quote_row(target,fee,status=="感染",status,cycle))
            if self.commander in ("kerrigan","stukov"):
                # 来源：level/points/remaining = slay_commanders.py:452-467 kerrigan_build
                #       （level = 1 + 已通关检查点 + slay_hero_level_caps.py:38-51 owned_levels）；
                #       levelCap = slay_overmind.py:27-28（凯瑞甘持有 overmind_sequence 时 200，其余 100）；
                #       traits 每行的 key/name/step 取自 slay_commanders.py:449-450 TRAITS；
                #       add 与 facility.py:210-221 allocate 的上下限一致（攻击间隔至多 14 点）。
                level, points, remaining = kerrigan_build(s,c,self.commander)
                result.update(level=level, levelCap=__import__("slay_overmind").level_cap(s,c,self.commander), remaining=remaining, traits=[
                    dict(key=key,name=label,points=count,delta=round(increment*count,2), step=increment,
                         add=remaining>0 and (key!="speed" or count<14)) for (key,label,increment),count in zip(TRAITS,points)])
            if self.commander == "artanis":
                # 来源：counts = slay_commanders.py:138-151 unity（无 commander_unity 遗物时四项全 0）；
                #       name = slay_commanders.py:16 FACTIONS 的中文名，
                #       bonus = count × FACTIONS[key][3]（同表每兵种增益）。
                counts = unity(s,c)
                result["factions"] = [dict(key=k,name=FACTIONS[k][1],count=counts[k],bonus=round(counts[k]*FACTIONS[k][3],2))
                                     for k in ("aiur","nerazim","purifier","taldarim")]
            for name in ledger["offers"]:
                price = s.price_for_item(name,c)
                bought = (self.commander!="stukov" and name in ledger["sold"]) or not self.has_room(name,owned)
                status = "支援栏已满" if name.startswith("potion::") and name not in ledger["sold"] and bought else "已获得" if bought else "军费不足" if not can_afford(price) else "购买"
                result["offers"].append(self.quote_row(name,price,not bought and can_afford(price),status,cycle))
            return result

    def buy(self, token):
        quote = self.quotes.pop(token,None)
        if not quote:return False
        s,c = self.rules,self.ctx
        name, cycle, price = quote
        ledger = self.stock()
        floor = __import__("slay_mengsk_statecraft").credit_floor(s, c)
        if ledger["cycle"]!=cycle or s.credits(c)-price<floor:return False
        def refund_if_seal():
            if __import__("slay_relic_expansion").owned(s, c, "express_seal") and price > 0:
                rooms = s.state(c).setdefault("rooms", {})
                rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + (price // 10)
        if self.commander=="stukov":
            if name in cultures.CULTURES:
                ok = cultures.infect(s,c,name,price)
                if ok: transaction(s, c, refund_if_seal)
                return ok
            
        if self.commander=="dehaka":
            from slay_dehaka_management import ITEM
            if name==ITEM:
                ok = price==s.price_for_item(name,c) and s.purchase(c,name)[0]
                if ok: transaction(s, c, refund_if_seal)
                return ok
            if name not in ledger["offers"] or name in ledger["sold"] or price!=s.price_for_item(name,c):return False
            def acquire():
                ok,_=s.purchase(c,name)
                if ok:
                    ledger["sold"].append(name)
                    refund_if_seal()
                return ok
            return transaction(s,c,acquire)
        owned = s._logic_owned_item_counts(c)
        permission = self.commander=="raynor" and name in s.TERRAN_MERCENARY_ITEMS
        if self.commander=="mengsk" and name in imperial_permissions():
            permission = True
            expected_perm = __import__("slay_mengsk_statecraft").royal_permission_price(s, c)
            if price!=expected_perm or owned.get(name) or not owned.get(imperial_permissions()[name]):return False
        elif permission:
            if name not in raynor_permissions(s):return False
            if owned.get(name) or not any(owned.get(base) for base,variants in s.MERCENARY_BASE_UNIT_EQUIVALENTS.items() if name in variants):return False
        elif name not in ledger["offers"] or (self.commander!="stukov" and name in ledger["sold"]) or not self.has_room(name,owned) or price!=s.price_for_item(name,c):return False
        def purchase():
            from slay_features import award
            state = s.state(c)
            before = state.get("purchases",{}).get(name,0)
            from slay_mengsk import SUPPLY_BUNKER
            if name==SUPPLY_BUNKER:
                # This paid permission is exclusive to the Imperial Command shop.
                state.setdefault("purchases",{})[name]=1
            elif name.startswith("potion::"):
                from slay_adventure_gear import add_gear
                if not add_gear(s,c,name):raise ValueError("当前无法接收这项支援")
            else:
                award(s,c,[name])
                if state["purchases"].get(name,0)!=before+1:raise ValueError("当前无法获得该军需品")
            state["spent"] = int(state.get("spent",0))+price
            refund_if_seal()
            if not permission and self.commander!="stukov":ledger["sold"].append(name)
        transaction(s,c,purchase)
        return True

    def allocate(self, key, step):
        if self.commander not in ("kerrigan","stukov"):return False
        s,c=self.rules,self.ctx
        level,points,remaining=kerrigan_build(s,c,self.commander)
        names=[t[0] for t in TRAITS]
        if key=="reset":points=[0]*len(names)
        elif key in names and step in (-1,1):
            i=names.index(key)
            if step==1 and (remaining==0 or key=="speed" and points[i]>=14) or step==-1 and not points[i]:return False
            points[i]+=step
        else:return False
        transaction(s,c,lambda:data(s,c).update({"stukov_traits" if self.commander=="stukov" else "traits":dict(zip(names,points))}))
        return True
