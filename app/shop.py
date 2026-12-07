from inventory import item_visuals
from slay_battle_potions import is_combat
from secrets import token_hex
from slay_expedition import transaction, records
from slay_zhcn import tr
from slay_adventure_shop import EXPAND, REFRESH, expansion, price as service_price, rewards_pending
from slay_run_options import selected_shop_races
from slay_shop_stock import technology_bucket, owned_technology_pool
from slay_performance import read_scope, ui_read

import slay_unit_removal as removal
from slay_events import loss_pool, discard_item
from slay_adventure_gear import POTION, split, title, catalog_entry
from slay_consumable_actions import owned_selection, discard_owned

def protected_relic(name):
    return name.startswith('commander_') or bool(catalog_entry('relic::'+name).get('initial_only'))


def leveled(s, entry):
    # slay_command_ui.py:209-217 的原样规则（Kivy 版读模块级 slay_the_starcraft，这里读同一个规则对象）。
    # 名字取法同 :212：Kivy 写 .get('canonical_name', entry['id'])，默认值会被求值 —— inventory_rows
    # 的行没有 id（slay_the_starcraft.py:5913-5935），这里用 or 保持同一个取值、不抛 KeyError。
    name = entry.get('canonical_name') or entry['id']
    if split(name)[0]: return False
    if name == s.NOVA_BOYFRIEND or s._is_stackable_progressive_item(name): return True
    if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS + s.KERRIGAN_CUSTOM_ITEMS + s.SPEAR_CUSTOM_ITEMS: return True
    data = s._item_table().get(name)
    return data is not None and getattr(data, 'quantity', 1) > 1


def stackable(s, entry):
    # slay_command_ui.py:201-207；名字取法同 leveled（.get 的默认值见那边的注释）。
    name = entry.get('canonical_name') or entry.get('id', '')
    prefix, _ = split(name)
    if prefix: return prefix == POTION
    data = s._item_table().get(name)
    return data is not None and getattr(data, 'quantity', 1) != 1


def holding_text(s, entry):
    # slay_command_ui.py:219-222；0 持有那一支取 :124 的 Not Owned（holding_text 自己只会说「已获得」，
    # 是 :124 用 count 把它换成 Not Owned 的）。
    from slay_expedition import lang
    if leveled(s, entry): return lang('Level: ', '等级：') + str(entry.get('total', 1))
    if not entry.get('total'): return lang('Not Owned', '未获得')
    if stackable(s, entry): return lang('Owned ×', '持有 ×') + str(entry.get('total', 1))
    return lang('Owned', '已获得')


def origin_text(s, entry):
    # slay_command_ui.py:224-230
    from slay_expedition import lang
    if str(entry.get('canonical_name', '')).startswith(('relic::', 'boon:', 'blessing:')): return ''
    origins = []
    for key, en, zh in (('ap_count', 'Supplies', '军需品'), ('shop_count', 'Shop', '商店')):
        if entry.get(key): origins.append(lang(en, zh) + (' ' + str(entry[key]) if stackable(s, entry) else ''))
    return lang('Source: ', '来源：') + ' · '.join(origins) if origins else ''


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
            if primal(ctx):sections=[("原始进化",s.shop_stock(ctx))]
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
                    elif name == EXPAND:
                        # 冒险模式的「扩展商店槽位」（slay_adventure_shop.install 把 ITEMS 挂进「商店」分组）。
                        category = "service"
                    elif name.startswith("relic::"):
                        from slay_adventure_gear import shop_relic_allowed
                        if not shop_relic_allowed(name[7:]):continue
                        category = "relic"
                    elif name.startswith("potion::") and is_combat(name[len("potion::"):]):
                        category = "consumable"
                    elif name in table or name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
                        if not technology_bucket(s,ctx,name,table,owned,races):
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
            if generation != hold.get("generation", generation):
                used = [name for name in hold.get("used", []) if name in offers]
                for slot in ("pending","second"):
                    pending=hold.pop(slot,None)
                    if pending in offers and pending not in used:used.append(pending)
                hold.update(generation=generation, used=used)
                s._persist_state(ctx)
            # 持有 / 来源：Kivy 的 holding_text / origin_text（slay_command_ui.py:219-230）读的键
            # 就是 inventory_rows 发的 canonical_name / ap_count / shop_count / total
            # （slay_the_starcraft.py:5913-5935）；模板行形状同 :124 的 {'id':name,'total':count}。
            holdings = {entry.get("canonical_name"): entry for entry in s.inventory_rows(ctx)}
            states = s.shop_render_states(ctx, list(offers))
            from slay_features import display_related_tech
            tabs = {}
            for name, (category, group) in offers.items():
                bought, allowed, price = states[name]
                held = holdings.get(name, {"canonical_name": name, "total": 0})
                token = token_hex(12)
                # 来源：slay_features.py:96 display_related_tech（Kivy 的 technology_grid 用它，
                # slay_command_ui.py:92-125 组图标、:471 挂进检视栏）；key 是 event_detail 的机器键。
                related=([dict(key="item:"+tech, name=tr(s.shop_entry_display_name(tech)),
                               description=tr(s.shop_entry_description(tech) or ""), owned=count>0,
                               **item_visuals(s,tech))
                          for tech, count in display_related_tech(ctx,name)] if name in table else [])
                self.quotes[token] = name, price, category
                tabs.setdefault(tr(group), []).append(name)
                rows.append(dict(itemId=name, name=tr(s.shop_entry_display_name(name)), group=tr(group),
                                 category=category, price=price, locked=name in (hold.get("pending"),hold.get("second")),
                                 lockUsed=name in hold.get("used", []),
                                 canLock=category == "technology" and name not in hold.get("used", []),
                                 eligible=bool(allowed), bought=bought,
                                 # 来源：slay_command_ui.py:219-230（holding_text / origin_text 的返回）；
                                 # 入参 entry 由 inventory_rows（slay_the_starcraft.py:5913-5935）给。
                                 holding=holding_text(s, held), origin=origin_text(s, held),
                                 description=tr(s.shop_entry_description(name)), token=token,
                                 related=related, **item_visuals(s,name)))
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
        # 冒险模式下 rows 已含 shop::slots（上面的 EXPAND 分支），这里补每类商品栏位数与下一次买断价。
        extra = {}
        if __import__("slay_expedition").enabled(ctx):
            extra = dict(slots=expansion(s, ctx), slotsPrice=service_price(s, ctx, EXPAND))
        return dict(developerShop=developer_shop(ctx), credits=wallet, creditFloor=floor, refreshPrice=refresh_price, rows=rows, refreshToken=self.refresh_token,
                    sections=[dict(title=title, names=names) for title, names in tabs.items()],
                    commander=ctx.slay_config.get("commander_id") or "",
                    removeOptions=remove_options,discardOptions=discard_options,removePrice=remove_price,
                    canRefresh=(wallet - refresh_price >= floor) and not rewards_pending(s,ctx), **extra)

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
        matches = [r for r in self.developer_index if commander_allows_potion(ctx,r[0]) and term in r[3] and group in ("全部",r[2])]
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
                rooms['credit_bonus'] = int(rooms.get('credit_bonus', 0)) + 50
            transaction(s, ctx, refund_eraser)
        return ok,'当前物品无法丢弃。'

    def generation(self):
        return self.rules.victory_count(self.ctx) + int(self.rules.state(self.ctx).get("shop_reroll_nonce",0))

    def hold(self):
        return records(self.rules,self.ctx).setdefault("desktop_shop_hold", {})

    def lock(self, token):
        quote = self.quotes.pop(token, None)
        if not quote or quote[2] != "technology":
            return False, "该科技已下架，请重新选择。"
        s, ctx = self.rules, self.ctx
        name = quote[0]
        if name not in s.shop_stock(ctx):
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
        return transaction(s,ctx,toggle), "锁定栏已满或该科技已保留过。"

    def refresh(self, token):
        s, ctx = self.rules, self.ctx
        if not token or token != getattr(self, "refresh_token", None):
            return False, "刷新请求已失效。"
        self.refresh_token = None
        floor = __import__("slay_mengsk_statecraft").credit_floor(s, ctx)
        refresh_price = self.refresh_price()
        if rewards_pending(s,ctx) or s.credits(ctx) - refresh_price < floor:
            return False, f"请先领取奖励并确认军费余额未超出透支额度（需 {refresh_price} 军费）。"
        if __import__("slay_expedition").enabled(ctx):
            return s.purchase(ctx, "shop::refresh")
        def reroll():
            st = s.state(ctx)
            previous = list(s.shop_stock(ctx))
            st["spent"] = int(st.get("spent",0)) + refresh_price
            nonce = st["shop_reroll_nonce"] = int(st.get("shop_reroll_nonce",0)) + 1
            cycle = s.victory_count(ctx)
            st.update(shop_cycle=cycle, shop_cycle_purchases={}, shop_potions_bought=[],
                      shop_cycle_purchase_victory_count=cycle,shop_stock_logic_version=s.SHOP_STOCK_LOGIC_VERSION)
            st["shop_stock"] = s._roll_shop_stock(ctx,cycle,reroll_nonce=nonce,previous_stock=previous)
            st["shop_sale_items"] = []
            __import__("slay_performance").invalidate(ctx)
            s.shop_sale_items(ctx,preserve=False)
            return True
        return transaction(s,ctx,reroll), ""

    def buy(self,token):
        quote = self.quotes.pop(token,None)
        if quote is None:
            return False,"商品报价已失效。"
        s,ctx = self.rules,self.ctx
        name,expected,category = quote
        bought,allowed,price = s.shop_render_states(ctx,[name])[name]
        from slay_mengsk_statecraft import insufficient_funds, spending_power
        available = spending_power(s, ctx)
        if price > available: return False, insufficient_funds(price, available)
        if not allowed or price!=expected:
            return False,"价格、余额或购买资格已变化。"
        self.quotes.clear()
        def purchase():
            ok, message = s.purchase(ctx,name)
            if ok:
                hold = self.hold()
                for slot in ("pending","second"):
                    if hold.get(slot)==name:hold.pop(slot)
            return ok, message
        return transaction(s,ctx,purchase)
