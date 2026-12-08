"""Third-sector gifts shared by mission setup and the expedition launcher."""
import random

GIFTS = {
    "storm": ("灵能风暴", "获得本指挥官单位池中的全部单位和建筑。每新获得一种，获得两项当前可用的随机科技。", "btn-ability-protoss-psistorm"),
    "caster": ("施法者之力", "己方有能量的单位能量上限翻倍，能量恢复速度提高至三倍。", "btn-ability-protoss-feedback"),
    "guide": ("塔萨达机动战术指南", "己方空军阵亡时转向并加速撞向击杀者，对半径2.2内的敌人造成范围伤害。伤害等于阵亡单位最大生命值的二分之一乘以其占用的补给。爆蚊除外。", "btn-unit-protoss-carrier"),
    "call": ("远方通话", "每场战斗胜利时，用随机消耗品填满物资栏与支援栏的空位。", "btn-ability-terran-scannersweep-color"),
    "vision": ("先知视野", "揭示随机事件点，可提前查看后续战斗的简报、事件选项及补给点的遗物。", "btn-unit-protoss-oracle"),
}

def has(s, ctx, key):
    effect = "tassadar_" + key
    rooms = s.state(ctx).get("rooms", {})
    disabled = rooms.get("disabled_items", ())
    return (effect in rooms.get("expedition", {}).get("gear", {}).get("relics", ())
            and effect not in disabled and "relic::" + effect not in disabled)

def options(s, ctx, mid):
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:tassadar:{mid}")
    return [dict(id="tassadar_"+key, relic="tassadar_"+key, title=GIFTS[key][0], initial=True)
            for key in rng.sample(sorted(GIFTS), 3)]

def acquired(s, ctx, effect, mid):
    from slay_battle_supplies import completed_battles
    from slay_expedition import records, grant
    from slay_checkpoint_cards import eligible_cards
    from slay_reward_roster import roster
    from slay_performance import invalidate
    from slay_balance import unit
    if effect == "tassadar_call":
        records(s,ctx)["tassadar_call_seen"] = list(completed_battles(s,ctx))
    if effect != "tassadar_storm":
        return
    owned = s._logic_owned_item_counts(ctx)
    from slay_commanders import COMMANDERS, starting_defenses, imperial_permissions, raynor_permissions, BROOD_WAR_MERCS
    commander=ctx.slay_config.get("commander_id")
    members=set(roster(s,ctx) or ())
    if commander in COMMANDERS:
        members.update(starting_defenses(COMMANDERS[commander]))
    if commander=="mengsk":members.update(imperial_permissions())
    if commander=="raynor":members.update(raynor_permissions(s))
    if commander=="kerrigan":members.update(BROOD_WAR_MERCS)
    if commander=="stukov":
        from slay_stukov_culture import ADVANCED,mercenaries
        members.update(ADVANCED,mercenaries())
    if commander=="dehaka":
        from slay_dehaka_genetics import unlocked_unit_ids,unit_rows
        members.difference_update(unit_rows()[key].get("item") for key in unlocked_unit_ids(s,ctx))
    new = sorted(n for n in members if n and not owned.get(n) and not s.purchased_count(ctx,n))
    if not new:
        return
    grant(s,ctx,new)
    invalidate(ctx)
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:storm:{mid}")
    from slay_meta_tech import TECH
    from slay_performance import read_scope
    from slay_shop_stock import stock_scope
    with read_scope(ctx),stock_scope(ctx):
        table=s._item_table()
        counts=s._logic_owned_item_counts(ctx)
        pool={n:((TECH[n][3] if n in TECH else (s._duplicate_owned_cap(n,table[n]) or 1))
                 -counts.get(n,0)) for n in eligible_cards(s,ctx) if n in table and not unit(s,n)}
        if commander=="dehaka":
            from slay_dehaka_shop import rows
            pool.update({name:row["max_purchase_level"]-s.purchased_count(ctx,name) for name,row in rows().items()})
    pool={n:cap for n,cap in pool.items() if cap>0}
    for _ in new:
        picks=rng.sample(sorted(pool),min(2,len(pool)))
        grant(s,ctx,picks)
        for n in picks:
            pool[n]-=1
            if not pool[n]:del pool[n]
    invalidate(ctx)

def refill(s,ctx):
    from slay_battle_supplies import completed_battles
    from slay_adventure_gear import available_catalog, consumable_storage, gear, add_gear
    from slay_expedition import records
    if not has(s,ctx,"call"):
        return
    seen = records(s,ctx).setdefault("tassadar_call_seen",[])
    for mid in sorted(set(completed_battles(s,ctx)).difference(seen)):
        seen.append(mid)
        rng = random.Random(f"{ctx.slay_config.get('run_seed')}:call:{mid}")
        inventory = gear(s,ctx)
        pool = sorted(available_catalog(ctx,"potion"))
        for slot, cap in (("potions",inventory["capacity"]),("support",6)):
            choices = [n for n in pool if consumable_storage(inventory,n)[0] == slot]
            while choices and len(inventory[slot]) < cap:
                item = rng.choice(choices)
                if not add_gear(s,ctx,"potion::"+item):
                    choices.remove(item)
        s._persist_state(ctx)
