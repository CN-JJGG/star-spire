from inventory import item_visuals
import slay_abathur_parts as assembly
import slay_relic_shop50 as market
from slay_battle_potions import is_combat
from secrets import token_hex
from slay_expedition import transaction, records
from slay_zhcn import tr
from slay_adventure_shop import REFRESH, price as service_price, rewards_pending
from slay_run_options import selected_shop_races
from slay_shop_stock import technology_bucket, owned_technology_pool
from slay_performance import read_scope, ui_read

import slay_unit_removal as removal
from slay_events import loss_pool, discard_item
from slay_adventure_gear import title, catalog_entry
from slay_consumable_actions import owned_selection, discard_owned

def protected_relic(name):
    return name.startswith('commander_') or bool(catalog_entry('relic::'+name).get('initial_only'))


class Shop:
    def __init__(self,rules,ctx):
        self.rules = rules
        self.ctx = ctx
        self.quotes = {}
        self.developer_index = None
        self.developer_quotes = {}

    def refresh_price(self):
        if __import__("slay_expedition").enabled(self.ctx):
            return self.rules.price_for_item(REFRESH, self.ctx)
        return service_price(self.rules, self.ctx, REFRESH)

    @ui_read
    def prepare_initial_stock(self):
        s, ctx = self.rules, self.ctx
        try:
            if rewards_pending(s, ctx):
                return False
            # Reuse persistent stock (including gear); roll back on failure.
            transaction(s, ctx, lambda: s.shop_sections(ctx))
        except Exception:
            import logging
            logging.exception("Initial shop stock preparation failed")
        return True

    @ui_read
    def snapshot(self):
        s,ctx = self.rules,self.ctx
        self.quotes.clear()
        rows = []
        with read_scope(ctx):
            s.shop_sale_items(ctx)  # Retire persisted sale flags before quoting a legacy save.
            sections = s.shop_sections(ctx)
            table = s._item_table()
            owned = s._owned_unlock_names(ctx)
            races = selected_shop_races(ctx)
            hold = self.hold()
            wallet = s.credits(ctx)
            offers = {}
            from slay_dehaka_genetics import enabled as primal, MODULE_PREFIX, UNIT_PREFIX, module_rows
            if primal(ctx):
                if ctx.slay_config.get("nightmare"):
                    from slay_adventure_gear import stock
                    shelf = stock(s,ctx)
                    for name in shelf["relics"]:
                        offers[name] = ("relic", "遗物")
                    for name in shelf["potions"]:
                        if is_combat(name[len("potion::"):]):
                            offers[name] = ("consumable", "消耗品 · 支援")
                elif market.owned(s,ctx,"spire_11"):
                    from slay_adventure_gear import stock, shop_relic_allowed
                    shelf = stock(s,ctx)
                    if shelf.get("pass_slot") and shelf.get("relics"):
                        name = shelf["relics"][-1]
                        if shop_relic_allowed(name[7:]):
                            offers[name] = ("relic", "遗物")
                sections=[("原始进化",s.shop_stock(ctx))]
            lab = assembly.enabled(ctx)
            for group, items in sections:
                for name in items:
                    if name == "potion::combat_5" or name in __import__("slay_battle_potions").MENGSK_SUPPORT_ITEMS:
                        continue
                    if primal(ctx):
                        if name.startswith(MODULE_PREFIX):
                            category=module_rows()[name[len(MODULE_PREFIX):]]["kind"]
                            group="器官" if category=="organ" else "基因"
                        elif name.startswith(UNIT_PREFIX):
                            category,group="primal","原始单位"
                        else:continue
                    elif name.startswith("relic::"):
                        from slay_adventure_gear import shop_relic_allowed
                        if not shop_relic_allowed(name[7:]):continue
                        category = "relic"
                    elif name.startswith("potion::") and is_combat(name[len("potion::"):]):
                        category = "consumable"
                    elif name in table or name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
                        if lab or not technology_bucket(s,ctx,name,table,owned,races):
                            continue
                        category = "technology"
                    else:
                        continue
                    offers[name] = (category, group)
            # Section extensions (including legacy or developer stock) can append offers.
            from slay_adventure_shop import expansion
            tech = [name for name, (kind, _) in offers.items() if kind == "technology"]
            eligible = owned_technology_pool(s, ctx, tech, table, owned)
            ordered = list(dict.fromkeys([hold.get("pending"), hold.get("second"), *tech]))
            from slay_meta_tech import shop_slots
            limit = shop_slots(s,ctx,expansion(s,ctx))
            if (ctx.slay_config.get("developer_mode") or ctx.slay_config.get("unlock_all")) and len(eligible)>limit:
                import random
                from slay_shop_stock import sample_technology_stock
                locked = list(dict.fromkeys(n for n in (hold.get("pending"),hold.get("second")) if n in eligible))
                rng = random.Random(f"{ctx.slay_config.get('run_seed')}:display:{self.generation()}")
                visible = set(locked + sample_technology_stock(s,rng,eligible-set(locked),limit-len(locked)))
            else:
                visible = set([name for name in ordered if name in eligible][:limit])
            for name in tech:
                if name not in visible:
                    del offers[name]
            generation = self.generation()
            if lab:
                from slay_assets_resolver import local_item_icon
                from slay_commanders import data
                state = data(s,ctx)
                stock = assembly.shelf(s,ctx,limit,hold)
                for name in stock:
                    if name in state["ab_market"]["sold"]:
                        continue
                    row = assembly.entry(name,state)
                    row["price"] = assembly.quote(s,ctx,name,state)
                    token = token_hex(12)
                    self.quotes[token] = name,row["price"],row["category"]
                    icon = assembly.PARTS[name.split("::")[1]]["icon"]
                    rows.append(dict(itemId=name,token=token,eligible=True,bought=False,
                                     locked=name in (hold.get("pending"),hold.get("second")),
                                     lockUsed=name in hold["used"],canLock=name not in hold["used"],
                                     icon=local_item_icon(name,"icons/btn-"+icon+".png"),**row))
            if not lab and generation != hold.get("generation", generation):
                used = [name for name in hold.get("used", []) if name in offers]
                for slot in ("pending","second"):
                    pending=hold.pop(slot,None)
                    if pending in offers and pending not in used:used.append(pending)
                hold.update(generation=generation, used=used)
                s._persist_state(ctx)
            states = s.shop_render_states(ctx, list(offers))
            # The rules renderer reports ownership counts, including rewards.
            # Only receipts from this shop describe purchases of these offers.
            receipts = records(s, ctx).get("desktop_shop_purchases", {})
            categories = {category for category, _ in offers.values()}
            stamps = {category: self.purchase_stamp(category) for category in categories}
            for name, (category, group) in offers.items():
                _, allowed, price = states[name]
                stamp = stamps[category]
                receipt = receipts.get(category, {})
                bought = receipt.get("stamp") == stamp and name in receipt["items"]
                token = token_hex(12)
                self.quotes[token] = name, price, category, stamp
                rows.append(dict(itemId=name, name=tr(s.shop_entry_display_name(name)), group=tr(group),
                                 category=category, price=price, locked=name in (hold.get("pending"),hold.get("second")),
                                 lockUsed=name in hold.get("used", []),
                                 canLock=category == "technology" and name not in hold.get("used", []),
                                 eligible=bool(allowed), bought=bought,
                                 description=tr(s.shop_entry_description(name)), token=token,
                                 **item_visuals(s,name)))
            market.apply_promotions(s,ctx,rows,self.quotes)
            self.services = {}
            remove_options, discard_options = [], []
            remove_price = removal.price(s, ctx)
            from slay_commanders import RECRUIT_LABELS
            for name in removal.choices(s,ctx):
                token = token_hex(12)
                self.services[token] = ('unit',name,remove_price)
                remove_options.append(dict(token=token,name=RECRUIT_LABELS.get(name,tr(s.shop_entry_display_name(name)))))
            for kind in ('relic','potion'):
                for name in dict.fromkeys(loss_pool(s,ctx,kind)):
                    if kind=='relic' and protected_relic(name):
                        continue
                    selection = None
                    if kind=='potion':
                        selection,reason = owned_selection(s,ctx,'potion::'+name)
                        if not selection or reason:continue
                    token = token_hex(12)
                    self.services[token] = (kind,name,selection)
                    discard_options.append(dict(token=token,name=('遗物 · ' if kind=='relic' else '消耗品 · ')+tr(title(s,kind+'::'+name))))
            self.quoted_generation = self.generation()
            self.refresh_token = token_hex(12)
        from slay_developer_mode import enabled as developer_shop
        floor = __import__("slay_mengsk_statecraft").credit_floor(s, ctx)
        refresh_price = self.refresh_price()
        return dict(developerShop=developer_shop(ctx), credits=wallet, creditFloor=floor, refreshPrice=refresh_price, rows=rows, refreshToken=self.refresh_token,
                    commander=ctx.slay_config.get("commander_id") or "",
                    removeOptions=remove_options,discardOptions=discard_options,removePrice=remove_price,
                    canRefresh=(wallet - refresh_price >= floor) and not rewards_pending(s,ctx))

    def developer_page(self, query="", group="全部", page=0):
        from slay_developer_mode import enabled, catalog, PREFIX
        from slay_balance import unit
        s, ctx = self.rules, self.ctx
        if not enabled(ctx):
            raise ValueError("此存档未启用开发者商店。")
        if self.developer_index is None:
            table = s._item_table()
            index = []
            for key in catalog(s):
                if key.startswith("relic::"): kind = "遗物"
                elif key.startswith("potion::") or key in s.POTION_CATALOG: kind = "消耗品"
                elif key.startswith(PREFIX): kind = "效果"
                elif key.startswith("bundle:"): kind = "组合"
                elif key in table and unit(s,key): kind = "单位与建筑"
                else: kind = "科技"
                title = tr(s.shop_entry_display_name(key))
                index.append((key, title, kind, (title + " " + key).casefold()))
            self.developer_index = sorted(index, key=lambda row: (row[1],row[0]))
        from slay_battle_potions import commander_allows_potion
        term = query.strip().casefold()
        from slay_adventure_gear import gear_race_allowed
        matches = [r for r in self.developer_index if term in r[3] and group in ("全部",r[2])
                   and commander_allows_potion(ctx,r[0]) and
                   (not r[0].startswith('relic::nm_') or gear_race_allowed(ctx,r[0]))]
        pages = max(1,(len(matches)+11)//12)
        page = min(max(0,page),pages-1)
        self.developer_quotes.clear()
        rows = []
        with read_scope(ctx):
            for key,title,kind,_ in matches[page*12:page*12+12]:
                allowed = s.developer_catalog_can_buy(ctx,key)
                price = s.price_for_item(key,ctx)
                token = token_hex(12)
                if allowed:self.developer_quotes[token]=(key,price)
                rows.append(dict(name=title,category=kind,token=token,eligible=bool(allowed),
                                 price=price,description=tr(s.shop_entry_description(key)),**item_visuals(s,key)))
        return dict(rows=rows,page=page,pages=pages,total=len(matches))

    def developer_buy(self, token):
        from slay_developer_mode import enabled
        s,ctx=self.rules,self.ctx
        quote=self.developer_quotes.pop(token,None)
        if not enabled(ctx) or not quote:
            return False,"当前无法购买该商品。"
        key,price=quote
        if not s.developer_catalog_can_buy(ctx,key) or s.price_for_item(key,ctx)!=price:
            return False,"商品资格或价格已变化。"
        from slay_mengsk_statecraft import insufficient_funds, spending_power
        available = spending_power(s, ctx)
        if price > available: return False, insufficient_funds(price, available)
        return s.developer_catalog_purchase(ctx,key)

    def service(self, token):
        quote = getattr(self,'services',{}).pop(token,None)
        s,ctx = self.rules,self.ctx
        if not quote or self.quoted_generation!=self.generation() or rewards_pending(s,ctx):
            return False,'当前选择已失效。'
        kind,name,value = quote
        if kind=='unit':
            if value!=removal.price(s,ctx):return False,'移除价格已变化。'
            return removal.remove(s,ctx,name)
        has_eraser = __import__('slay_relic_expansion').owned(s,ctx,'eraser')
        if kind=='potion':
            ok,_ = discard_owned(s,ctx,value)
        else:
            ok = not protected_relic(name) and transaction(s,ctx,lambda: discard_item(s,ctx,'relic',name))
        if ok and has_eraser:
            def refund_eraser():
                rooms = s.state(ctx).setdefault('rooms', {})
                rooms['credit_bonus'] = int(rooms.get('credit_bonus', 0)) + 70
            transaction(s, ctx, refund_eraser)
        return ok,'当前物品无法丢弃。'

    def generation(self):
        return self.rules.victory_count(self.ctx) + int(self.rules.state(self.ctx).get("shop_reroll_nonce",0))

    def purchase_stamp(self, category):
        state = self.rules.state(self.ctx)
        stamp = [self.rules.victory_count(self.ctx), state.get("shop_reroll_nonce", 0)]
        if category in ("relic", "consumable"):
            gear_stock = records(self.rules, self.ctx).get("gear", {}).get("stock", {})
            stamp.append(gear_stock.get("token"))
        return stamp

    def hold(self):
        return records(self.rules,self.ctx).setdefault("desktop_shop_hold", {})

    def lock(self, token):
        quote = self.quotes.pop(token, None)
        if not quote or quote[2] not in ("technology","component","catalyst"):
            return False, "该商品已下架，请重新选择。"
        s, ctx = self.rules, self.ctx
        name = quote[0]
        if quote[2] in ("component","catalyst"):
            from slay_commanders import data
            if not assembly.enabled(ctx):
                return False,"该商品已下架。"
            market=data(s,ctx).get("ab_market",{})
            if name not in market.get("stock",[]) or name in market["sold"]:
                return False,"该商品已下架。"
        elif name not in s.shop_stock(ctx):
            return False, "该科技已下架。"
        def toggle():
            hold = self.hold()
            if name in hold.get("used", []) or self.generation() != getattr(self,"quoted_generation",None):
                return False
            slots=("pending","second") if __import__("slay_overmind").has(s,ctx,"chaos") else ("pending",)
            for slot in slots:
                if hold.get(slot)==name:
                    hold.pop(slot)
                    return True
            slot=next((slot for slot in slots if not hold.get(slot)),None)
            if not slot and len(slots)>1:return False
            hold[slot or "pending"]=name
            hold["generation"]=self.generation()
            return True
        return transaction(s,ctx,toggle), "锁定栏已满或该商品已保留过。"

    def refresh(self, token):
        s, ctx = self.rules, self.ctx
        if not token or token != getattr(self, "refresh_token", None):
            return False, "刷新请求已失效。"
        self.refresh_token = None
        with read_scope(ctx):
            floor = __import__("slay_mengsk_statecraft").credit_floor(s, ctx)
            refresh_price = self.refresh_price()
            if rewards_pending(s,ctx) or s.credits(ctx) - refresh_price < floor:
                return False, f"请先领取奖励并确认军费余额未超出透支额度（需 {refresh_price} 军费）。"
        if __import__("slay_expedition").enabled(ctx):
            return s.purchase(ctx, "shop::refresh")
        def reroll():
            st = s.state(ctx)
            previous = list(s.shop_stock(ctx))
            from slay_adventure_shop import economy
            budget = economy(s,ctx)
            budget["refreshes"] = int(budget.get("refreshes",0)) + 1
            st["spent"] = int(st.get("spent",0)) + refresh_price
            nonce = st["shop_reroll_nonce"] = int(st.get("shop_reroll_nonce",0)) + 1
            cycle = s.victory_count(ctx)
            st.update(shop_cycle=cycle, shop_cycle_purchases={}, shop_potions_bought=[],
                      shop_cycle_purchase_victory_count=cycle,shop_stock_logic_version=s.SHOP_STOCK_LOGIC_VERSION)
            st["shop_stock"] = s._roll_shop_stock(ctx,cycle,reroll_nonce=nonce,previous_stock=previous)
            st["shop_sale_items"] = []
            market.refresh(s,ctx,refresh_price)
            __import__("slay_performance").invalidate(ctx)
            s.shop_sale_items(ctx,preserve=False)
            return True
        return transaction(s,ctx,reroll), ""

    def buy(self,token):
        quote = self.quotes.pop(token,None)
        if quote is None:
            return False,"商品报价已失效。"
        s,ctx = self.rules,self.ctx
        name, expected, category = quote[0], quote[1], quote[2]
        # 阿巴瑟实验室货架（component / catalyst）走 assembly 自己的报价，不带商店周期戳。
        stamp = quote[3] if len(quote) > 3 else None
        if stamp is not None and stamp != self.purchase_stamp(category):
            return False, "商品报价已失效。"
        if category in ("component","catalyst"):
            self.quotes.clear()
            return transaction(s,ctx,lambda:market.checkout(s,ctx,name,expected,
                               lambda:assembly.purchase(s,ctx,name,expected,self.hold())))
        if category=="technology" and assembly.enabled(ctx):
            return False,"阿巴瑟的商店不出售科技。"
        _, allowed, price = s.shop_render_states(ctx,[name])[name]
        from slay_mengsk_statecraft import insufficient_funds, spending_power
        available = spending_power(s, ctx)
        if price > available: return False, insufficient_funds(price, available)
        if not allowed or price!=expected:
            return False,"价格、余额或购买资格已变化。"
        self.quotes.clear()
        def purchase():
            ok, message = market.checkout(s,ctx,name,price,lambda:s.purchase(ctx,name))
            if ok:
                receipts = records(s, ctx).setdefault("desktop_shop_purchases", {})
                receipt = receipts.get(category, {})
                if receipt.get("stamp") != stamp:
                    receipt = receipts[category] = {"stamp": stamp, "items": []}
                if name not in receipt["items"]:
                    receipt["items"].append(name)
                hold = self.hold()
                for slot in ("pending","second"):
                    if hold.get(slot)==name:hold.pop(slot)
            return ok, message
        return transaction(s,ctx,purchase)
