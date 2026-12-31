"""Desktop inventory projection. The owning game rules validate every use."""
from secrets import token_hex
from slay_performance import ui_read
from slay_assets_resolver import local_item_icon

_RELIC_THRESHOLDS = {
    "stone_sword": ("stone_sword_wins", 3, "高危或首领胜场"),
    "rusty_pocket_watch": ("rusty_watch_wins", 3, "未用支援品的胜场"),
    "empty_lunchbox": ("lunchbox_count", 5, "装填次数"),
    "blank_medal": ("blank_medal_wins", 2, "高危胜场"),
    "whistle_candy": ("candy_no_shop_wins", 6, "未消费胜场"),
}
_RELIC_BATTLE_CYCLES = {"endless_candy": 2, "magnifying_glass": 2, "ammo_crate": 3}
_MARKET_RELIC_PROGRESS = {
    "spire_01": ("本层返还次数", 2),
    "spire_03": ("本层补助次数", 1),
    "spire_04": ("本层折扣已用", 1),
    "spire_05": ("本层典当次数", 2),
    "spire_10": ("下场额外晶体矿", None),
    "spire_45": ("累计消费军费", 1000),
}
_ROUTE_RELIC_PROGRESS = {
    "spire_02": ("stamps", "已收集邮票", 3),
    "spire_12": ("scale_battles", "本星区战斗进度", 4),
    "spire_46": ("compass_nodes", "高危或未知节点", 4),
}


def relic_progress(s, ctx, effect):
    """Project saved counts without running settlement or changing the save."""
    from slay_expedition import records
    journey = records(s, ctx)
    state = journey.get("relic_expansion", {})

    def threshold(label, current, target):
        if target is None:
            return dict(label=label, current=max(0, int(current)), target=None)
        return dict(label=label, current=max(0, min(int(current), target)), target=target)

    if effect in _MARKET_RELIC_PROGRESS:
        from slay_relic_shop50 import progress
        label, target = _MARKET_RELIC_PROGRESS[effect]
        if effect == "spire_45":
            from slay_relic_shop50 import gear_target
            target = gear_target(ctx)
        return [threshold(label, progress(s, ctx, effect), target)]
    rewards = journey.get("spire_rewards", {})
    if effect in _ROUTE_RELIC_PROGRESS:
        key, label, target = _ROUTE_RELIC_PROGRESS[effect]
        return [threshold(label, rewards.get(key, 0), target)]
    if effect == "spire_09":
        battles = int(rewards.get("box_battles", 0))
        return [threshold("已开箱" if battles >= 4 else "开箱进度", battles, 4),
                threshold("箱内军费", rewards.get("box_funds", 0), None)]
    if effect in ("spire_13", "spire_16"):
        key = "notepad" if effect == "spire_13" else "punches"
        # Already committed bonuses belong to the current battle, not the next one.
        count = max(0, int(state.get(key, 0)) - int(state.get("field_spent", {}).get(key, 0)))
        if key == "notepad":
            return [threshold("下场加成层数", min(count, 3), 3),
                    threshold("下场额外晶体矿", min(count, 3) * 130, None)]
        return [threshold("下场奖励次数", count, None),
                threshold("下场额外晶体矿", count * 260, None),
                threshold("下场额外高能瓦斯", count * 130, None)]
    if effect == "spire_17":
        support = journey.get("gear", {}).get("support", ())[:6]
        return [threshold("不同支援品种类", len(set(filter(None, support))), 3)]
    if effect == "spire_20":
        from slay_relic_expansion import specimen_sets
        return [threshold("完整遗物组合", specimen_sets(s, ctx), 4)]
    if effect == "spire_22":
        return [threshold("冷却已过场次", 2 - int(rewards.get("lock_cooldown", 0)), 2)]
    if effect in _RELIC_THRESHOLDS:
        key, target, label = _RELIC_THRESHOLDS[effect]
        return [threshold(label, state.get(key, 0), target)]
    if effect in _RELIC_BATTLE_CYCLES:
        target = _RELIC_BATTLE_CYCLES[effect]
        count = int(state.get("battle_count", {}).get(effect, 0))
        return [threshold("战斗进度", count % target, target)]
    if effect == "bone_shard":
        return [threshold("单位科技", int(state.get("bone_shard_count", 0)) % 4, 4)]
    if effect == "book_five_rings":
        from slay_zhcn import tr
        partial = [(unit, int(count) % 4) for unit, count in state.get("book_progress", {}).items() if int(count) % 4]
        partial.sort(key=lambda entry: (-entry[1], entry[0]))
        return [threshold(tr(s.shop_entry_display_name(unit)), count, 4) for unit, count in partial] or [
            threshold("单一单位科技", 0, 4)
        ]
    if effect == "signpost":
        path = s.chosen_path(ctx)
        node = s.node(ctx, path[-1]) if path else None
        act = int((node or {}).get("act", 0) or 0)
        count = 2 if state.get("signpost_relic_act") == act else int(
            bool(state.get("signpost_last_was_event")) and state.get("signpost_last_act") == act
        )
        return [threshold("本阶层连续事件", count, 2)]
    if effect == "spoils_map":
        return [threshold("兑现次数", bool(state.get("spoils_map_cashed")), 1)]
    if effect == "old_compass":
        return [threshold("下场加成就绪", bool(state.get("old_compass_pending")), 1)]
    if effect in ("light_pack", "copper_weight"):
        slots = len(journey.get("gear", {}).get("support", ()))
        if effect == "light_pack":
            return [threshold("支援栏空位", 6 - slots, 6)]
        return [threshold("已占用支援栏", slots, 6)]
    if effect == "anvil":
        from slay_relic_expansion import full_tech_unit_count
        return [threshold("科技集齐兵种", full_tech_unit_count(s, ctx), 8)]
    if effect == "artillery_rule":
        from slay_commanders import imperial_permissions
        owned = s._logic_owned_item_counts(ctx)
        return [threshold("皇家卫队兵种", sum(owned.get(name, 0) > 0 for name in imperial_permissions()), 5)]
    if effect == "amber_chunk":
        from slay_dehaka_genetics import equipped_module_counts, module_rows
        modules = module_rows()
        equipped = equipped_module_counts(journey.get("dehaka_genetics", {}))
        organs = sum(count for key, count in equipped.items() if modules.get(key, {}).get("kind") == "organ")
        return [threshold("已装备器官", organs, 10)]
    if effect == "warp_stone":
        from slay_commanders import unity
        factions = unity(s, ctx)
        return [threshold("完整派系套数", min(factions.get(key, 0) for key in ("aiur", "nerazim", "taldarim", "purifier")), 10)]
    if effect == "piggy_bank":
        stacks = max(0, int(state.get("piggy_bank_stacks", 0)))
        return [threshold("待结算层数", stacks, None), threshold("待结算军费", stacks * 55, None)]
    if effect == "red_inkpad":
        return [threshold("下场额外晶体矿", state.get("red_inkpad_minerals", 0), None)]
    return []


def item_visuals(s,name):
    from slay_adventure_gear import catalog_entry
    from slay_item_quality import grade
    icon = catalog_entry(name).get("icon") if name.startswith(("potion::","relic::")) else None
    return dict(quality=grade(s,name), icon=local_item_icon(name, str(icon or s.shop_entry_icon(name) or "")))

def _armory_related(ctx, unit, grants):
    """Merge the current combat grants without changing purchases or shop eligibility."""
    from slay_features import base_unit, related_tech
    levels = dict(related_tech(ctx, unit))
    parent = base_unit(unit) if grants else None
    if parent:
        # Mercenaries also receive the contact upgrades of their regular chassis.
        for name, level in related_tech(ctx, parent):
            if name in grants:
                levels.setdefault(name, level)
    for name, level in levels.items():
        if name in grants:
            yield name, max(1, level), "\n来源 · " + grants[name]["source"]
        else:
            yield name, level, ""


class Inventory:
    def __init__(self, rules, ctx):
        self.rules = rules
        self.ctx = ctx
        self.tokens = {}

    @ui_read
    def snapshot(self):
        import slay_adventure_gear as gear
        from slay_run_options import disabled_items
        self.tokens.clear()
        from slay_consumable_actions import owned_selection
        from slay_expedition import UNIT_CATEGORIES
        from slay_run_options import disable_key
        from slay_zhcn import tr
        data = gear.gear(self.rules, self.ctx) if gear.enabled(self.ctx) else {}
        disabled = set(disabled_items(self.rules, self.ctx))
        rows = []
        groups = (("support","战斗支援"),("relics","持有遗物"))
        for storage, label in groups:
            for index, effect in enumerate(data.get(storage, [])):
                name = (gear.RELIC if storage == "relics" else gear.POTION) + effect
                action = "" if storage == "relics" else "arm"
                token = token_hex(12)
                frozen, reason = owned_selection(self.rules,self.ctx,name,index,storage) if storage in ("potions","support") else (None,"")
                self.tokens[token] = (storage,index,effect,action,frozen if not reason else None)
                from slay_initial_relics import relic_counter
                description=gear.effect_description(self.rules,name)
                title=gear.title(self.rules,name)
                commander=__import__("slay_commanders").definition(self.ctx) or {}
                if effect==commander.get("relic") and __import__("slay_overmind").has(self.rules,self.ctx,"sequence"):
                    title+=" · 已进化"
                    description+="\n\n超级进化序列　"+__import__("slay_overmind").EVOLUTION[self.ctx.slay_config["commander_id"]]
                counters = relic_progress(self.rules, self.ctx, effect) if storage == "relics" else []
                rows.append(dict(counter=relic_counter(self.rules,self.ctx,effect) if storage=="relics" else "",name=title,group=label,category="遗物" if storage=="relics" else "消耗品",
                                 description=description,token=token,action=action,
                                 discard=bool(frozen and not reason),disabled=name in disabled,related=[],count=1,**item_visuals(self.rules,name),
                                 **({"progress": counters} if counters else {})))
        from slay_stukov_hero import LAB_CAPACITY_QUALITY, permanent_capacity_tech
        from slay_commanders import recruit_roster, recruitment_id, BUILDING_TECH, RECRUIT_LABELS
        roster=recruit_roster(self.rules,recruitment_id(self.ctx.slay_config))
        from slay_meta_tech import TECH
        from slay_local_item_ids import RESEARCH_NAMES
        import slay_dehaka_genetics as primal
        chamber=primal.enabled(self.ctx)
        modules=primal.module_rows() if chamber else {}
        inventory = list(self.rules.inventory_rows(self.ctx))
        present = {row.get("canonical_name", row["name"]) for row in inventory}
        for tech in RESEARCH_NAMES:
            if tech not in present and self.rules.basic_research_level(self.ctx, tech):
                inventory.append(dict(name=tech, section=self.rules.shop_category_for_item(tech,self.ctx)))
        from slay_balance import innate_for
        inherent = set(innate_for(self.ctx))
        from slay_expedition import records
        commander = records(self.rules, self.ctx).get("commander", {})
        inherent.update(entry["technology"] for entry in commander.get("talent_history", ()) if entry.get("technology"))
        from slay_raynor_bar import armory_technologies
        bar_tech = armory_technologies(self.rules,self.ctx)
        bar_items = {entry["item"]:entry for entry in bar_tech if entry["item"]}
        # Keep the original save counts, but show only the ranks applied in combat.
        from slay_hero_level_caps import RECKLESS_CAP
        from slay_meta_tech import ZERG_TECH
        caps = {n: TECH[n][3] for n in ZERG_TECH if TECH[n][3] > 1}
        for key in ("KERRIGAN_RECKLESS_POWER", "KERRIGAN_RECKLESS_SPEED"):
            if hasattr(self.rules, key):
                caps[getattr(self.rules, key)] = RECKLESS_CAP
        listed = set()
        for row in inventory:
            canonical=row.get("canonical_name",row["name"])
            if canonical in inherent or canonical in self.rules.RETIRED_BASIC_RESEARCH or canonical.startswith((gear.RELIC,gear.POTION)):continue
            if canonical in caps:
                row = dict(row, total=min(caps[canonical], row.get("total", 1)))
            if canonical in RESEARCH_NAMES:
                row = dict(row, display_name=RESEARCH_NAMES[canonical], total=self.rules.basic_research_level(self.ctx, canonical))
            section=row.get("section","General Upgrades")
            module=modules.get(canonical.removeprefix(primal.MODULE_PREFIX)) if canonical.startswith(primal.MODULE_PREFIX) else None
            effect_type={"Permanent Mutations":"诅咒","Permanent Blessings":"祝福","Permanent Boons":"祝福"}.get(row.get("category"))
            if effect_type and not module:
                rows.append(dict(name=tr(row["name"]),group=effect_type,category="战斗效果",description=tr(row.get("description","")),
                                 icon=row.get("icon") or "",quality=1,count=row.get("total",1),token="",action="",discard=False,disabled=False,related=[]))
                continue
            from slay_balance import unit
            category="单位" if canonical not in BUILDING_TECH and (canonical in roster or section in UNIT_CATEGORIES or unit(self.rules,canonical)) else "科技"
            if module:category="器官" if module["kind"]=="organ" else "基因"
            related = []
            if category=="单位":
                for tech, count, source in _armory_related(self.ctx,canonical,bar_items):
                    count = min(count, caps.get(tech, count))
                    related.append(dict(name=tr(self.rules.shop_entry_display_name(tech)),
                                        description=tr(self.rules.shop_entry_description(tech) or "")+source,owned=count>0,count=count,
                                        **item_visuals(self.rules,tech)))
            name=disable_key(self.rules,canonical)
            capacity_tech = permanent_capacity_tech(self.ctx, canonical)
            visuals = item_visuals(self.rules, canonical)
            if capacity_tech:
                visuals["quality"] = LAB_CAPACITY_QUALITY
            token=token_hex(12);action="toggle" if category=="科技" and not capacity_tech else ""
            self.tokens[token]=("inventory",0,name,action,None)
            rows.append(dict(name=TECH[canonical][0] if canonical in TECH else RECRUIT_LABELS.get(canonical,tr(row.get("display_name",row["name"]))),group=tr(section),category=category,
                             description=TECH[canonical][1] if canonical in TECH else tr(row.get("description") or self.rules.shop_entry_description(canonical) or ""),related=related,count=row.get("total",1),**visuals,token=token,action=action,discard=False,disabled=name in disabled and not capacity_tech))
            if category=="科技" and canonical in bar_items:
                listed.add(canonical)
                rows[-1]["description"] += "\n来源 · " + bar_items[canonical]["source"]
        for entry in bar_tech:
            item = entry["item"]
            if item in listed:
                continue
            detail = entry["desc"]
            visuals = dict(icon=entry["icon"],quality=1)
            if item:
                listed.add(item)
                visuals = item_visuals(self.rules,item)
                detail = tr(self.rules.shop_entry_display_name(item))+"\n"+detail
            rows.append(dict(name=entry["name"], group="游骑兵酒馆", category="科技",
                             description=detail+"\n来源 · "+entry["source"],
                             **visuals, count=1, token="", action="",
                             discard=False, disabled=False, related=[]))
        return dict(rows=rows,primal=chamber,summary="　".join(f"{label} {len(data.get(key,[]))}" for key,label in groups))

    def use(self,token,discard=False):
        import slay_adventure_gear as gear
        from slay_consumable_actions import discard_owned
        from slay_run_options import toggle_disabled,disable_key
        record=self.tokens.pop(token,None)
        if record is None:return False
        storage,index,effect,action,frozen=record
        if discard:return bool(frozen) and discard_owned(self.rules,self.ctx,frozen)[0]
        if storage=="inventory":
            if action!="toggle":return False
            if not any(disable_key(self.rules,r.get("canonical_name",r["name"]))==effect for r in self.rules.inventory_rows(self.ctx)):return False
            return toggle_disabled(self.rules,self.ctx,effect)
        values=gear.gear(self.rules,self.ctx).get(storage,[])
        if not 0<=index<len(values) or values[index]!=effect:return False
        if storage=="relics":return False
        from slay_battle_potions import select_combat
        return action=="arm" and select_combat(self.ctx,index)
