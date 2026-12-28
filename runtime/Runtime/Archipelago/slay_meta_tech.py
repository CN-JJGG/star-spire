"""Cross-race research that modifies the launcher and checkpoint picker."""
SHOP_CODE="Shop Password"
EXTRA_OPTION="Extra Checkpoint Option"
# Display name, description, rarity, maximum level, original SC2 artwork.
TECH={
    SHOP_CODE:("商店暗号","科技商店每级增加一个科技商品栏位，最多五级。",1,5,"btn-tips-mercenary.png"),
    EXTRA_OPTION:("额外选项","检查点科技抽取提供四个选项，选择其中一个。",3,1,"btn-ability-terran-scannersweep-color.png"),
}

# Ordered by the bit positions used by the mission protocol.
ECONOMY_TECH = {
    'Deep Prospecting': ('深层勘探', '任务开始时，战场上的晶体矿和瓦斯资源储量翻倍。', 2, 1, 'icon-mineral-nobg.png'),
    'Rich Mineral Refining': ('富矿精炼', '把普通晶体矿脉转化为富矿。', 3, 1, 'icon-mineral-zerg.png'),
    'Rich Vespene Wells': ('高产瓦斯气泉', '把普通瓦斯气泉转化为高产瓦斯气泉。', 3, 1, 'btn-ability-kerrigan-vespeneefficiency.png'),
    'Resource Allocation': ('资源调拨', '根据持有兵种数，任务开局额外获得晶体矿和等量瓦斯：1–4种为40，5–9种为60，10–13种为90，14种以上为120。', 2, 1, 'btn-building-terran-supplydepot.png'),
    'Standardized Construction': ('标准化施工', '己方建筑的建造速度提高25%。', 2, 1, 'btn-upgrade-swann-scvdoublerepair.png'),
    'Worker Thrusters': ('工勤推进器', '工作单位的移动速度提高20%。', 1, 1, 'btn-scv-cliffjump.png'),
    'Efficient Hauling': ('高效采运', '工作单位每次采矿或采气多携带1点资源。', 2, 1, 'btn-unit-terran-mule.png'),
    'Emplacement Firepower': ('阵地火力', '己方建筑的攻击速度提高15%。', 2, 1, 'btn-upgrade-karax-turretattackspeed.png'),
    'Coordinated Production': ('协同生产', '持有1–4、5–9、10–13、14种及以上兵种时，单位生产速度分别提高2.4%、4%、5.6%、7.2%。', 2, 1, 'btn-building-terran-techreactor.png'),
}
TECH.update(ECONOMY_TECH)
TECH["Resource Exchange"] = ("资源置换", "孵化场、虫穴与主巢可将3晶体矿兑换为1瓦斯，或将1瓦斯兑换为2晶体矿。", 2, 1, "btn-tips-resourcecaches.png")
from slay_zerg_research import FEEDING_CAP, ROWS as ZERG_ROWS
TECH["Progressive Feeding Rooms"] = ("渐进式哺育室", f"每级使每座孵化场、虫穴和主巢多提供2人口，最多{FEEDING_CAP}级。", 1, FEEDING_CAP, "btn-building-zerg-hatchery.png")
ZERG_TECH = {"Resource Exchange", "Progressive Feeding Rooms"}
TECH.update({name: (row["name"], row["description"], row["quality"], row["max_level"], row["icon"])
             for name, row in ZERG_ROWS.items()})
ZERG_TECH.update(ZERG_ROWS)
from slay_legendary_research import ROWS, AIUR
TECH.update({name:(r["name"],r["description"],5,3 if name==AIUR else 1,r["icon"]) for name,r in ROWS.items()})

def economy_config(s, ctx):
    from slay_balance import unit
    from slay_commanders import (recruit_roster, recruitment_id, MENGSK_STRUCTURES,
                                 RAYNOR_STRUCTURES, PROTOSS_STRUCTURES, RACIAL_DEFENSES)
    from slay_stukov_culture import BUILDINGS
    from slay_run_options import disabled_items
    counts = s._logic_owned_item_counts(ctx)
    disabled = set(disabled_items(s, ctx))
    mask = sum(1 << bit for bit, name in enumerate(ECONOMY_TECH)
               if max(counts.get(name, 0), s.purchased_count(ctx, name)) > 0 and name not in disabled)
    if __import__("slay_overmind").has(s,ctx,"sequence"):
        mask |= {"raynor":512,"artanis":1024,"mengsk":2048,"stukov":4096}.get(ctx.slay_config.get("commander_id"),0)
    from slay_tassadar import has
    if has(s,ctx,'caster'):
        mask |= 8192
    if has(s,ctx,'guide'):
        mask |= 16384
    if active_level(s, ctx, "Resource Exchange"):
        mask |= 32768
    if not mask:
        return 0, 0
    structures = set(s.DEFENSIVE_STRUCTURE_ITEMS).union(MENGSK_STRUCTURES, RAYNOR_STRUCTURES,
        PROTOSS_STRUCTURES, BUILDINGS, *RACIAL_DEFENSES.values(), ("Nydus Worm", "Echidna Worm"))
    roster = set(recruit_roster(s, recruitment_id(ctx.slay_config)))
    size = sum(1 for name, count in counts.items() if count > 0 and name not in structures
               and (name in roster or unit(s, name)))
    return mask, sum(size >= threshold for threshold in (1, 5, 10, 14))

def owned_level(s,ctx,name):
    return min(TECH[name][3],max(0,s._logic_owned_item_counts(ctx).get(name,0)))

def active_level(s,ctx,name):
    from slay_run_options import disabled_items
    return 0 if name in disabled_items(s,ctx) else owned_level(s,ctx,name)

def shop_slots(s,ctx,existing_extra):
    bonus = 0
    if __import__('slay_relic_expansion').owned(s, ctx, 'blank_blueprint'):
        if __import__('slay_dehaka_genetics').enabled(ctx):
            bonus = 1
        else:
            from slay_commanders import recruitment_id, recruitment
            cid = recruitment_id(getattr(ctx, 'slay_config', {}))
            if cid and recruitment(s, ctx)[0] != 'unit':
                bonus = 1
    if __import__('slay_relic_expansion').owned(s, ctx, 'order_form'):
        bonus += 2
    base = 10 if ctx.slay_config.get("nightmare") else 5 + active_level(s,ctx,SHOP_CODE)
    return base + max(0,existing_extra) + bonus
