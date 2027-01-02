"""Commander facilities share save transactions with the expedition shop."""
import random
from secrets import token_hex
import slay_stukov_culture as cultures
from inventory import item_visuals
from slay_commanders import (FACTIONS, TRAITS, trait_caps, data, facility_catalog as catalog, kerrigan_build,
                             imperial_permissions, panel_skill_available, raynor_permissions, recruitment_id, unity)
from slay_expedition import transaction
from slay_hero_level_caps import level_items, maxed, research_cap, research_maxed
from slay_performance import read_scope
from slay_stukov_hero import LAB_CAPACITY_ITEM, LAB_CAPACITY_QUALITY, capacity_tech_price, permanent_capacity_tech
from slay_zhcn import tr
import slay_kerrigan as kh


class Facility:
    def __init__(self, rules, ctx):
        self.rules, self.ctx = rules, ctx
        self.quotes = {}
        self.lab_actions = {}

    @property
    def commander(self):
        return "dehaka" if __import__("slay_dehaka_genetics").enabled(self.ctx) else recruitment_id(self.ctx.slay_config)

    def records_sale(self, name):
        return self.commander != "stukov" or name in level_items(self.rules, "stukov")

    def has_room(self, name, owned):
        s, c = self.rules, self.ctx
        if name in kh.QUEEN_TECH:
            return kh.enabled(c) and kh.QUEEN_TECH[name] not in kh.council(kh.ledger(s,c))[0]
        if self.commander=="kerrigan" and not panel_skill_available(s,c,name):return False
        if self.commander=="stukov" and name.startswith("potion::"):
            from slay_adventure_gear import consumable_room
            return consumable_room(s,c,name[8:])
        if self.commander == "dehaka":return s.can_buy_shop_item(c,name)
        if self.commander == "stukov":
            if permanent_capacity_tech(c, name):return True
            if name in cultures.mercenaries():return not owned.get(name,0)
            from slay_stukov_hero import replaced_in_lab, specs
            row=specs().get(name)
            if not row or replaced_in_lab(c, row):return False
            level=kerrigan_build(s,c,"stukov")[0]
            return (not maxed(s, c, "stukov") if row["kind"] == "level" else
                    level >= row.get("required_level", 0) and owned.get(name, 0) < row["max_level"])
        if self.commander == "mengsk":
            from slay_mengsk import SALVAGE, GUARD
            if name.startswith("potion::"):
                from slay_adventure_gear import gear
                return len(gear(s,c).get("support", [])) < 6
            if not panel_skill_available(s,c,name):return False
            if name == SALVAGE and not owned.get(GUARD,0):return False
            return max(owned.get(name,0),s.purchased_count(c,name)) < int(s._duplicate_owned_cap(name,s._item_table().get(name)) or 1)
        if name in level_items(s):
            return not maxed(s, c, "kerrigan")
        if research_cap(s, name) is not None:
            return not research_maxed(s, c, name, owned)
        if name in s.SPEAR_CUSTOM_ITEMS:
            cap = 255
        else:
            item = s._item_table().get(name)
            cap = int(s._duplicate_owned_cap(name,item) or 1) if item else 1
        return owned.get(name, 0) < cap

    def offer_price(self, name):
        if name in kh.QUEEN_TECH:return kh.queen_price(self.ctx,kh.QUEEN_TECH[name])
        return self.rules.price_for_item(name,self.ctx)

    def stock(self):
        s, c = self.rules, self.ctx
        ledger = data(s, c).setdefault("facility", {})
        cycle = s.victory_count(c)
        if ledger.get("cycle") != cycle or ledger.get("commander") != self.commander:
            owned = s._logic_owned_item_counts(c)
            if self.commander == "dehaka":
                from slay_shop_stock import stock_scope
                from slay_dehaka_shop import rows
                with stock_scope(c):
                    pool = [n for n in rows() if self.has_room(n, owned)]
            else:
                pool = [n for n in catalog(s,self.commander) if n.startswith("potion::") or self.has_room(n,owned)]
            if self.commander == "stukov":
                pool = [name for name in pool if not permanent_capacity_tech(c, name)]
            rng = random.Random(f"{c.slay_config.get('run_seed')}:{self.commander}:facility:{cycle}")
            base_slots = 4 if self.commander=="stukov" else 3
            if __import__("slay_relic_expansion").owned(s, c, "express_seal"):
                base_slots += 1
            queen=kh.queen_stock(s,c,ledger,cycle) if self.commander=="kerrigan" else None
            count=min(base_slots-int(bool(queen)),len(pool))
            offers=rng.sample(pool,count)
            if queen:offers.append(queen)
            ledger.update(cycle=cycle, commander=self.commander, offers=offers, sold=[])
            s._persist_state(c)
        elif self.commander in ("mengsk","kerrigan"):
            # Repair only stale prerequisite offers carried over from an older save.
            offers = ledger["offers"]
            if self.commander=="kerrigan" and "queen_seen" not in ledger:
                # Preserve every existing quote on the first visit after updating.
                queen=kh.queen_stock(s,c,ledger,cycle)
                if queen:
                    offers.append(queen)
                    s._persist_state(c)
            invalid = [name for name in offers if name not in ledger["sold"] and not panel_skill_available(s,c,name)]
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
        if name in kh.QUEEN_TECH:
            return dict(price=price,eligible=allowed,status=status,token=token,**kh.queen_offer(name))
        from slay_stukov_hero import lab_passive_text
        display_name, description = lab_passive_text(self.ctx, name) or (
            s.shop_entry_display_name(name), s.shop_entry_description(name))
        visuals = item_visuals(s, name)
        if self.commander == "dehaka":
            from slay_dehaka_shop import rows, counts
            skill = rows().get(name)
            if skill and skill["max_rank"] > 1:
                rank = skill["default_rank"] + counts(s,self.ctx)[skill["short"]]
                display_name = f"{tr(display_name)} · {rank}/{skill['max_rank']} 级"
        if self.commander == "stukov":
            from slay_stukov_hero import specs
            from slay_stukov_lab import enabled

            if permanent_capacity_tech(self.ctx, name):
                visuals["quality"] = LAB_CAPACITY_QUALITY
            elif enabled(self.ctx) and specs().get(name, {}).get("kind") == "ability":
                description = tr(description) + "\n研发后，突变容量上限增加1点。"
        return dict(name=tr(display_name), description=tr(description),
                    price=price, eligible=allowed, status=status, token=token, **visuals)

    def snapshot(self):
        s,c = self.rules,self.ctx
        self.quotes.clear()
        self.lab_actions.clear()
        with read_scope(c):
            if self.commander == "abathur":
                from slay_abathur import roster, CAPACITY
                state = data(s,c)
                builds = roster(state)
                return dict(commander="abathur", credits=s.credits(c), creditFloor=0,
                            permissions=[], offers=[], plans=builds, capacity=CAPACITY,
                            workshop=__import__("slay_abathur_parts").workshop(state),
                            active=state.get("abathur_active","2" if "2" in builds else None))
            ledger = self.stock()
            wallet, owned = s.credits(c), s._logic_owned_item_counts(c)
            floor = __import__("slay_mengsk_statecraft").credit_floor(s, c)
            def can_afford(cost): return wallet - cost >= floor
            cycle = ledger["cycle"]
            result = dict(commander=self.commander, credits=wallet, creditFloor=floor, permissions=[], offers=[])
            if self.commander == "dehaka":
                from slay_dehaka_management import ITEM
                fee=s.price_for_item(ITEM,c)
                import slay_dehaka_genetics as genetics
                from slay_adventure_shop import remaining
                exhausted = not __import__("slay_developer_mode").enabled(c) and remaining(s, c) <= 0
                capacity_full = genetics.state(s,c)["organ_capacity"] >= genetics.catalog()["limits"]["organ_capacity_cap"]
                available=self.has_room(ITEM,owned)
                result["services"]=[self.quote_row(ITEM,fee,available and can_afford(fee),"容量已满" if capacity_full else "次数用尽" if exhausted else "军费不足" if not can_afford(fee) else "购买",cycle)]
            if self.commander == "raynor":
                from slay_raynor_bar import snapshot as bar_snapshot, buy as bar_buy
                result["cantina"] = bar_snapshot(s,c)
                for key in result["cantina"].pop("actions"):
                    self.lab_actions[key] = (bar_buy, (key,))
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
                from slay_stukov import bonuses
                import slay_stukov_lab as lab
                counts,used,capacity,fee=cultures.status(s,c)
                result.update(used=used,capacity=capacity,fee=fee,bonuses=bonuses(s,c),cultures=[])
                for target,base in cultures.CULTURES.items():
                    status=("已培养" if counts.get(target) else "需要"+tr(s.shop_entry_display_name(base)) if not counts.get(base)
                            else "感染点数不足" if used>=capacity else "军费不足" if not can_afford(fee) else "感染")
                    result["cultures"].append(self.quote_row(target,fee,status=="感染",status,cycle))
                if lab.enabled(c):
                    result["lab"] = self.lab_snapshot(lab)
            if self.commander == "kerrigan":
                result["leviathan"] = kh.snapshot(s,c)
            if self.commander in ("kerrigan","stukov"):
                caps=trait_caps(s,c,self.commander)
                traits=[(key,label,-0.05 if self.commander=="kerrigan" and key=="speed" else step)
                        for key,label,step in TRAITS]
                level, points, remaining = kerrigan_build(s,c,self.commander)
                from slay_hero_training import snapshot as training_snapshot
                result['training']=training_snapshot(self,owned,level,remaining)
                result.update(level=level, levelCap=__import__("slay_overmind").level_cap(s,c,self.commander), remaining=remaining, traits=[
                    dict(key=key,name=label,points=count,cap=caps[key],delta=round(increment*count,2), step=increment,
                         add=remaining>0 and count<caps[key]) for (key,label,increment),count in zip(traits,points)])
            if self.commander == "artanis":
                counts = unity(s,c)
                result["factions"] = [dict(key=k,name=FACTIONS[k][1],count=counts[k],bonus=round(counts[k]*FACTIONS[k][3],2))
                                     for k in ("aiur","nerazim","purifier","taldarim")]
            if self.commander == "stukov":
                from slay_stukov_hero import replaced_in_lab, specs
                offers = [name for name in ledger["offers"] if not replaced_in_lab(c, specs().get(name, {}))
                          and not permanent_capacity_tech(c, name)]
                if permanent_capacity_tech(c, LAB_CAPACITY_ITEM):
                    cost = capacity_tech_price(s, c)
                    allowed = can_afford(cost)
                    result["capacityOffer"] = self.quote_row(
                        LAB_CAPACITY_ITEM, cost, allowed, "购买" if allowed else "军费不足", cycle)
            else:
                offers = ledger["offers"]
            for name in offers:
                price = self.offer_price(name)
                bought = (self.records_sale(name) and name in ledger["sold"]) or not self.has_room(name,owned)
                status = "支援栏已满" if name.startswith("potion::") and name not in ledger["sold"] and bought else "已获得" if bought else "军费不足" if not can_afford(price) else "购买"
                if self.commander == "dehaka":
                    if name in ledger["sold"]:
                        status = "本轮已购"
                    elif exhausted:
                        status = "次数用尽"
                    elif bought:
                        status = "已满级"
                result["offers"].append(self.quote_row(name,price,not bought and can_afford(price),status,cycle))
            return result

    def lab_snapshot(self, lab):
        frame = lab.snapshot(self.rules, self.ctx)

        def token(action, *args):
            key = token_hex(12)
            self.lab_actions[key] = (action, args)
            return key

        for host in frame["hosts"]:
            host["clearToken"] = None
            for card in host["options"]:
                card["token"] = None
                if card["selected"]:
                    host["clearToken"] = token(lab.equip, host["id"], None)
                elif not card["reason"]:
                    card["token"] = token(lab.equip, host["id"], card["id"])
        for sample in frame["samples"]:
            sample["token"] = None if sample["reason"] else token(lab.cultivate, sample["id"])
        for plague in frame["hero"]["plagues"]:
            plague["token"] = None if plague["selected"] else token(lab.choose_plague, plague["id"])
        for tier, ascension in enumerate(frame["hero"]["ascensions"]):
            for option in ascension["options"]:
                option["token"] = token(lab.choose_ascension, tier, option["id"]) if ascension["available"] else None
        research = frame["protossResearch"]
        if research:
            for option in research["options"]:
                option["token"] = token(lab.choose_protoss, research["id"], option["id"])
        return frame

    def buy(self, token):
        if isinstance(token,str) and token.startswith('kerrigan:'):
            return kh.execute(self.rules,self.ctx,token)
        lab_action = self.lab_actions.pop(token, None)
        if lab_action:
            action, args = lab_action
            return action(self.rules, self.ctx, *args)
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
                rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + (price * 15 // 100)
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
        capacity_tech = self.commander == "stukov" and permanent_capacity_tech(c, name)
        permission = self.commander=="raynor" and name in s.TERRAN_MERCENARY_ITEMS
        if self.commander=="mengsk" and name in imperial_permissions():
            permission = True
            expected_perm = __import__("slay_mengsk_statecraft").royal_permission_price(s, c)
            if price!=expected_perm or owned.get(name) or not owned.get(imperial_permissions()[name]):return False
        elif permission:
            if name not in raynor_permissions(s):return False
            if owned.get(name) or not any(owned.get(base) for base,variants in s.MERCENARY_BASE_UNIT_EQUIVALENTS.items() if name in variants):return False
        elif (
            name not in ledger["offers"] and not capacity_tech
            or self.records_sale(name) and name in ledger["sold"]
            or not self.has_room(name,owned)
            or price!=(capacity_tech_price(s, c) if capacity_tech else self.offer_price(name))
        ):return False
        def purchase():
            from slay_features import award
            from slay_adventure_shop import economy, voucher_applies
            state = s.state(c)
            free_voucher = (price == 0 and not permission and not capacity_tech
                            and name not in kh.QUEEN_TECH and voucher_applies(s, c, price))
            if capacity_tech and (price != capacity_tech_price(s, c) or s.credits(c) - price < floor):
                return False
            before = state.get("purchases",{}).get(name,0)
            from slay_mengsk import SUPPLY_BUNKER
            if name in kh.QUEEN_TECH:
                if not kh.recruit(s,c,name):return False
            elif name==SUPPLY_BUNKER:
                # This paid permission is exclusive to the Imperial Command shop.
                state.setdefault("purchases",{})[name]=1
            elif name.startswith("potion::"):
                from slay_adventure_gear import add_gear
                if not add_gear(s,c,name):raise ValueError("当前无法接收这项支援")
            else:
                award(s,c,[name])
                if state["purchases"].get(name,0)!=before+1:raise ValueError("当前无法获得该军需品")
            state["spent"] = int(state.get("spent",0))+price
            if free_voucher:
                economy(s,c)["voucher_used"] = True
            refund_if_seal()
            if not permission and self.records_sale(name):ledger["sold"].append(name)
            return True
        return transaction(s,c,purchase)

    def allocate(self, key, step):
        if self.commander not in ("kerrigan","stukov"):return False
        s,c=self.rules,self.ctx
        level,points,remaining=kerrigan_build(s,c,self.commander)
        names=[t[0] for t in TRAITS]
        if key=="reset":points=[0]*len(names)
        elif key in names and step in (-1,1):
            i=names.index(key)
            if step==1 and (remaining==0 or points[i]>=trait_caps(s,c,self.commander)[key]) or step==-1 and not points[i]:return False
            points[i]+=step
        else:return False
        transaction(s,c,lambda:data(s,c).update({"stukov_traits" if self.commander=="stukov" else "traits":dict(zip(names,points))}))
        return True
