"""Journey-persistent Stukov grafts and the frozen battle configuration."""

import copy
import json
import random
from collections import Counter
from functools import lru_cache, wraps
from pathlib import Path

from slay_expedition import records, transaction


# Stable save IDs are independent of both localized names and catalog links.
GRAFTS = {
    "marine_zealot": ("marine", "zealot", "Infested Marine", 2),
    "tank_immortal": ("tank", "immortal", "Infested Siege Tank", 4),
    "tank_swarm_host": ("tank", "swarm_host", "Infested Siege Tank", 4),
    "karak_adept": ("camp", "adept", None, 2),
}
OLD_DONORS = {"swarm_host": "Swarm Host", "zergling": "Zergling"}
SAMPLE_NAMES = {"zealot": "狂热者", "adept": "使徒", "immortal": "不朽者", "swarm_host": "虫群宿主", "zergling": "跳虫"}
RACES = {"terran": "人类", "zerg": "异虫", "protoss": "星灵"}
PROTOSS_RESEARCH_VICTORIES = 1
SAMPLE_RACES = {
    "terran": frozenset(("ghost", "cyclone", "viking", "widow_mine", "raven", "science_vessel", "hercules")),
    "zerg": frozenset(("swarm_host", "zergling", "larva", "baneling", "hydralisk", "queen", "mutalisk",
                       "ravager", "infestor", "broodlord", "ultralisk", "mitoscarab", "scantipede", "roach", "viper")),
    "protoss": frozenset(("zealot", "adept", "immortal", "hightemplar", "sentry", "phoenix", "archon")),
}
DONOR_UNITS = {
    "ghost": ("Ghost", "stukov_heart::mercenary::InfestedGhost"),
    "cyclone": ("Cyclone",), "viking": ("Viking",),
    "swarm_host": ("Swarm Host",), "zergling": ("Zergling",),
    "baneling": ("Baneling",), "hydralisk": ("Hydralisk",),
    "queen": ("Brood Queen", "Swarm Queen", "stukov_heart::mercenary::QueenMP"),
    "mutalisk": ("Mutalisk", "stukov_heart::mercenary::EnthralledMutalisk"),
    "ravager": ("Ravager", "stukov_heart::mercenary::Ravager"),
    "infestor": ("Infestor", "stukov_heart::mercenary::EnthralledInfestor"),
    "broodlord": ("Brood Lord",), "ultralisk": ("Ultralisk",),
    "mitoscarab": ("Mitoscarab",), "scantipede": ("Scantipede",),
    "roach": ("Roach",), "viper": ("Viper",),
    "widow_mine": ("Widow Mine",), "raven": ("Raven", "stukov_heart::unit::InfestedRaven"),
    "science_vessel": ("Science Vessel",), "hercules": ("Hercules",),
}
LEGACY_DONORS = {
    "PlaguebringerStrain": "infestor",
    "EndlessHordeStrain": "zergling",
    "RapidGestationStrain": "swarm_host",
    "RelentlessSwarmStrain": "broodlord",
    "BioShrapnelStrain": "baneling",
    "SepticInfectionStrain": "roach",
    "MitosisStrain": "swarm_host",
    "VileMarauder": "infestor",
    "EndlessReconstitutionStrain": "ultralisk",
    "AbominationStrain": "viper",
    "CerberusMines": "widow_mine",
    "VultureReconstitutionStrain": "raven",
    "FungalBarrageStrain": "infestor",
    "SiphoningBulwarkStrain": "immortal",
    "SpineStabilizationStrain": "science_vessel",
    "DispersionStrain": "viper",
    "BacteriumSyndicateStrain": "viking",
    "PhantasmalStrain": "ghost",
    "PestilenceStrain": "infestor",
    "PsionicSporeStrain": "hercules",
    "ScattershotYamatoStrain": "mutalisk",
    "Hunter-Seeker Weapon (Raven)": "cyclone",
}
LEGACY_EXTRA_SAMPLES = {
    "roach": ("蟑螂", 1, "btn-unit-zerg-roach.png"),
    "viper": ("飞蛇", 2, "btn-unit-zerg-viper.png"),
    "widow_mine": ("寡妇雷", 2, "btn-unit-terran-widowmine.png"),
    "raven": ("铁鸦", 2, "btn-unit-terran-raven.png"),
    "science_vessel": ("科学船", 2, "btn-unit-terran-sciencevessel.png"),
    "hercules": ("大力神", 2, "btn-unit-terran-hercules.png"),
}
SAMPLE_COSTS = dict.fromkeys(("zealot", "adept", "swarm_host", "zergling"), 1)
SAMPLE_COSTS["immortal"] = 2
for _sample, (_name, _cost, _) in LEGACY_EXTRA_SAMPLES.items():
    SAMPLE_NAMES[_sample] = _name
    SAMPLE_COSTS[_sample] = _cost
WILD_DONOR_HOSTS = {"camp_mitoscarab": "mitoscarab", "camp_scantipede": "scantipede"}
WILD_DONORS = frozenset(WILD_DONOR_HOSTS.values())
HOST_NAMES = {"marine": "被感染的陆战队员", "tank": "被感染的攻城坦克", "camp": "野生营地"}
GRAFT_COPY = {
    "marine_zealot": ("狂热者嫁接", "获得护盾和潜地。强化兴奋剂提高战斗能力。"),
    "tank_immortal": ("不朽者嫁接", "移动时可触发应急护盾。架设后获得刚毅护盾。"),
    "tank_swarm_host": ("虫群宿主嫁接", "架设炮弹命中时孵化 3 只限时蝗虫。"),
    "karak_adept": ("使徒嫁接", "解锁野生营地和卡拉兽。卡拉兽能跃向敌人并产生限时幻影。"),
}
EXPERIMENT_ICONS = "../slay_stukov_experiments/icons"
from slay_stukov_culture import NEW_INFECTED_HOSTS, WILD_HOSTS

_GRAFT_DATA = Path(__file__).with_name("slay_stukov_experiments")
_WILD_DATA = json.loads((_GRAFT_DATA / "wild_grafts.json").read_text(encoding="utf-8"))
_COMBAT_DATA = json.loads((_GRAFT_DATA / "combat_grafts.json").read_text(encoding="utf-8"))
_WORKER_DATA = json.loads((_GRAFT_DATA / "worker_grafts.json").read_text(encoding="utf-8"))
for _row in (_WILD_DATA, _COMBAT_DATA, _WORKER_DATA):
    for _sample, (_name, _wins, _) in _row["samples"].items():
        SAMPLE_NAMES[_sample] = _name
        SAMPLE_COSTS[_sample] = 3 if _wins >= 4 else 2 if _wins >= 2 else 1
GRAFT_ICONS = {
    "marine_zealot": f"{EXPERIMENT_ICONS}/btn-icon-infested-marine_zealot.png",
    "tank_immortal": f"{EXPERIMENT_ICONS}/btn-icon-infested-siegetank_immortal.png",
    "tank_swarm_host": f"{EXPERIMENT_ICONS}/btn-icon-infested-siegetank_swarmhost.png",
    "karak_adept": f"{EXPERIMENT_ICONS}/btn-icon-infested-karak_adept.png",
}
HOST_ICONS = {
    "reaper": "../slay_stukov_heart/icons/btn-unit-collection-reaper-junker.png",
    "vulture": "../slay_stukov_heart/icons/infestedvultureicon.png",
    "diamondback": "btn-unit-zerg-infesteddiamondback.png",
    "raven": "btn-unit-terran-raven.png",
    "liberator": "btn-unit-zerg-infestedliberator.png",
    "marine": "btn-unit-zerg-infestedmarine.png",
    "tank": "btn-unit-zerg-infestedsiegetank.png",
    "camp": f"{EXPERIMENT_ICONS}/btn-structure-infested-wild_compound.png",
    "goliath": "../slay_stukov_heart/icons/infestedgoliathicon.png",
}
for _host in _WORKER_DATA["hosts"] + _COMBAT_DATA["hosts"] + [_COMBAT_DATA["goliath"]] + _WILD_DATA["hosts"]:
    HOST_NAMES[_host["id"]] = _host["name"]
    for _option in _host["options"]:
        _key = _option["id"]
        GRAFTS[_key] = (_host["id"], _option["sample"],
                        WILD_HOSTS.get(_host["id"]) or NEW_INFECTED_HOSTS.get(_host["id"]) or _host.get("unit"),
                        _host["load"])
        GRAFT_COPY[_key] = (_option["name"], _option["description"])
        _icon = _option["icon"]
        GRAFT_ICONS[_key] = _icon if _icon.startswith("../") else f"{EXPERIMENT_ICONS}/{_icon}"
SAMPLE_ICONS = {
    "zealot": "btn-unit-protoss-zealot.png",
    "adept": "btn-unit-protoss-adept.png",
    "immortal": "btn-unit-protoss-immortal.png",
    "swarm_host": "btn-unit-zerg-swarmhost.png",
    "zergling": "btn-unit-zerg-zergling.png",
    "larva": "btn-unit-zerg-larva.png",
    "baneling": "../effects/btn-unit-zerg-baneling.png",
    "hydralisk": "btn-unit-zerg-hydralisk.png",
    "queen": "btn-unit-zerg-queen.png",
    "hightemplar": "btn-unit-protoss-hightemplar.png",
    "mutalisk": "btn-unit-zerg-mutalisk.png",
    "ravager": "btn-unit-zerg-ravager.png",
    "sentry": "btn-unit-protoss-sentry.png",
    "infestor": "btn-unit-zerg-infestor.png",
    "phoenix": "btn-unit-protoss-phoenix.png",
    "broodlord": "btn-unit-zerg-broodlord.png",
    "ultralisk": "../effects/btn-unit-zerg-ultralisk.png",
    **{sample: icon for sample, (_, _, icon) in LEGACY_EXTRA_SAMPLES.items()},
}
PLAGUES = {
    "disease": ("1", "疾病瘟疫", "感染部队的普攻削弱敌方伤害，适合压制高输出部队。",
                "btn-ability-protoss-disintegration.png"),
    "frenzy": ("2", "狂乱瘟疫", "感染部队提高攻速和移速，远程射程减少1。",
               "btn-upgrade-zerg-swarmfrenzy.png"),
    "mutation": ("3", "突变瘟疫", "感染部队每次承伤叠加护甲和恢复，代价是移速降低。",
                 "btn-ability-zerg-genemutation-carapace.png"),
}
HERO_STAGES = (
    (1, "解锁传播瘟疫"),
    (30, "瘟疫预备 · 冷却缩短5秒"),
    (60, "毒株强化 · 提升所选瘟疫效果"),
    (90, "瘟疫精炼 · 冷却再缩短10秒"),
    (120, "解锁病毒飞升"),
)

PRIMAL_LEVEL = 150
PRIMAL_PLAGUES = {
    "disease": "全军普攻伤害提高10%，普攻使敌人染上疾病。",
    "frenzy": "全军攻击速度和移动速度提高25%。",
    "mutation": "全军获得2点护甲，每秒恢复4点生命值。",
}


FIRST_ASCENSION = {
    "corrosive": ("1", "腐蚀冲击", "造成100点伤害，使目标5秒内受到的伤害提高30%。",
                  "../slay_stukov_heart/icons/hero/btn-ability-zerg-corrosiveblast.png"),
    "automated": ("2", "自动精炼厂", "解锁自动精炼厂，无需工人。每次从普通气井采集 4 点瓦斯，从高能气井采集 8 点。",
                  "btn-building-terran-refineryautomated.png"),
    "vespene": ("3", "瓦斯提纯", "工人每趟瓦斯采集量提高 25%。自动精炼厂每次从普通气井采集 5 点瓦斯，从高能气井采集 10 点。",
                 "btn-ability-kerrigan-vespeneefficiency.png"),
}

SECOND_ASCENSION = {
    "beacon": ("1", "灵能信标强化", "传播瘟疫、腐蚀冲击和病毒飞升可以跨地图施放。目标7格内须有己方灵能单位，冷却缩短20%。",
               "btn-ability-zerg-creepteleport.png"),
    "conversion": ("2", "缓慢接管", "感染敌军30秒，每秒造成10点伤害。该敌军阵亡时按原人口孵化1至2个感染单位，持续45秒。",
                   "btn-ability-zerg-neuralparasite-color.png"),
    "plagued_body": ("3", "瘟疫躯体", "斯托科夫同时获得三种瘟疫，每5秒让5格内至多2个友军也获得三种瘟疫，持续10秒。主修毒株提前强化，传播间隔降为0.5秒。",
                    "btn-ability-zerg-genemutation-carapace.png"),
}
THIRD_ASCENSION = {
    "elite_guard": ("1", "精英卫队", "晋升己方战斗单位，增加30%最大生命值和护盾、20%伤害以及1点护甲和护盾护甲。近战额外提高15%攻速，远程额外增加1格射程。共9个名额，每单位占1至3个，阵亡或连续离队30秒后返还。",
                    "../slay_stukov_heart/icons/hero/btn-progression-mengsk-15-promotiongranted.png"),
    "supply_network": ("2", "补给网络", "工人可建造感染补给站。所有感染补给站共享运输空间，可跨站装卸。补给站可潜地转移至7格内的菌毯，在原地留下菌毯肿瘤。",
                        "btn-building-terran-supplydepot.png"),
    "living_siege": ("3", "活体攻城", "扎根地堡扩散菌毯，拔根移动时载员仍能开火。菌毯使敌方非生物建筑失效，任务目标和无敌建筑除外。",
                     "btn-building-stukov-infestedbunker.png"),
}
FOURTH_ASCENSION = {
    "life_absorption": ("1", "生命吸收", "斯托科夫获得100点最大生命值和1点护甲，普攻射程改为3.5。普攻向前方散播毒素，每次造成5点伤害，并使受影响敌人每秒受到3点伤害，持续2.5秒。攻击已染毒的目标时，抽取7格内染毒的敌人，每个造成40点伤害并回复斯托科夫15点生命值。",
                        "btn-upgrade-zerg-hydriaticacid.png"),
    "cellular_duplication": ("2", "细胞复制", "选中半径5.5格内至多8个己方常规战斗单位，5秒后各生成一个复制体。复制体继承原单位形态，生命值、护盾和伤害减半，不占人口，持续20秒。冷却300秒。",
                             "btn-upgrade-zerg-rapidgenesis.png"),
    "genetic_absorption": ("3", "基因吸收", "7格内有敌军阵亡时，随机获得一项加成。伤害、移速、攻速或最大生命值提高2.5%，或每秒额外恢复0.25点生命值。每项最多叠加8层，连续30秒未吸收时全部清空。",
                            "btn-upgrade-zerg-enduringcorruption.png"),
}
ASCENSION_TIERS = (
    ("first_ascension", 30, "首阶飞升抉择", FIRST_ASCENSION),
    ("second_ascension", 60, "二阶飞升抉择", SECOND_ASCENSION),
    ("third_ascension", 90, "三阶飞升抉择", THIRD_ASCENSION),
    ("fourth_ascension", 120, "四阶飞升抉择", FOURTH_ASCENSION),
)


def enabled_for_config(config):
    return config.get("commander_id") == "stukov" and config.get("stukov_experiments") is True


def enabled(ctx):
    return enabled_for_config(getattr(ctx, "slay_config", {}))


def lab(s, ctx):
    return records(s, ctx).setdefault("stukov_lab", {})


def hero_level(s, ctx):
    from slay_commanders import kerrigan_build

    return kerrigan_build(s, ctx, "stukov")[0]


def enemy_races(ctx, mid, mission=None):
    from worlds.sc2.mission_tables import MissionFlag, lookup_id_to_mission

    if mission is None:
        node = ctx.slay_config.get("nodes", {}).get(str(mid), {})
        mission = lookup_id_to_mission.get(int(node.get("launch_mission_id") or mid))
    if mission is None:
        return ()
    return tuple(race for race in RACES if mission.flags & MissionFlag["Vs" + race.title()])


def _sample_grant(s, ctx):
    from slay_stukov_hero import SAMPLE_GRANT_ITEM, STUKOV_HERO_UNLOCK, specs
    from slay_run_options import disabled_items

    if not enabled(ctx):
        return 0
    owned = s._logic_owned_item_counts(ctx)
    required = (SAMPLE_GRANT_ITEM, STUKOV_HERO_UNLOCK)
    if not all(owned.get(item, 0) > 0 for item in required):
        return 0
    if set(required).intersection(disabled_items(s, ctx)):
        return 0
    return int(hero_level(s, ctx) >= specs()[SAMPLE_GRANT_ITEM]["required_level"])


def sample_count(s, ctx, mid):
    """Raw samples per enemy race. Keep the preview and the victory receipt in sync."""
    from slay_gear_rules import mission_scope

    data = s.state(ctx).get("rooms", {}).get("expedition", {}).get("stukov_lab", {})
    battle = data.get("battles", {}).get(str(mid), {})
    if battle.get("scope") == mission_scope(s, ctx, mid) and "sample_count" in battle:
        return battle["sample_count"]
    node = s.node(ctx, mid) or {}
    bonus = _sample_grant(s, ctx)
    if node.get("boss") or node.get("room_type") == "boss" or node.get("act") == 4:
        return 4 + bonus
    return (3 if s.mission_is_difficulty_outlier(ctx, mid) else 2) + bonus


def award_samples(s, ctx, mid, receipt):
    if not enabled(ctx):
        return
    from slay_gear_rules import launch_mission, mission_scope

    data = lab(s, ctx)
    battle = data.get("battles", {}).get(str(mid), {})
    races = battle.get("enemy_races") if battle.get("scope") == mission_scope(s, ctx, mid) else None
    if races is None:
        races = enemy_races(ctx, mid, launch_mission(ctx, mid))
    raw = data.setdefault("raw_samples", {})
    amount = sample_count(s, ctx, mid)
    for race in dict.fromkeys(races):
        raw[race] = raw.get(race, 0) + amount
    if "protoss" in races:
        remaining, draws = protoss_research_state(s, ctx)
        data["protoss_victories"] = data.get("protoss_victories", 0) + 1
        data["protoss_per_victory"] = True
        if len(remaining) > len(draws):
            draws.append(_protoss_draw(ctx, remaining, receipt))
        data["protoss_draws"] = draws


def _protoss_draw(ctx, remaining, receipt):
    order = sorted(remaining)
    rng = random.Random(f"{ctx.slay_config.get('run_seed')}:stukov-protoss:{receipt}")
    rng.shuffle(order)
    return {"id": receipt, "order": order}


def _research_queue(ctx, data, remaining):
    draws = protoss_queue(data.get("protoss_draws", ()), remaining)
    # Legacy journeys earned one choice per two wins. Materialize an unused
    # half-credit on the next transaction, keeping previews read-only.
    if (not data.get("protoss_per_victory") and data.get("protoss_victories", 0) % 2
            and len(draws) < len(remaining)):
        draws.append(_protoss_draw(ctx, remaining, "legacy-protoss-credit"))
    return draws


def protoss_remaining(data, inventory):
    return SAMPLE_RACES["protoss"] - set(data.get("protoss_unlocked", ())) - {
        sample for sample in SAMPLE_RACES["protoss"] if inventory[sample] > 0
    }


def protoss_queue(draws, remaining):
    return [draw for draw in draws if remaining.intersection(draw["order"])][:len(remaining)]


def protoss_research_state(s, ctx):
    data = records(s, ctx).get("stukov_lab", {})
    remaining = protoss_remaining(data, sample_inventory(s._logic_owned_item_counts(ctx), data))
    return remaining, _research_queue(ctx, data, remaining)


def protoss_research_progress(s, ctx):
    remaining, draws = protoss_research_state(s, ctx)
    if len(remaining) <= len(draws):
        return None
    return 0  # Every eligible victory now fills the entire meter.


def pending_protoss(s, ctx):
    if not enabled(ctx) or not records(s, ctx).get("stukov_lab"):
        return 0
    return len(protoss_research_state(s, ctx)[1])


def choose_protoss(s, ctx, draw_id, sample):
    if not enabled(ctx):
        return False

    def change():
        data = lab(s, ctx)
        remaining, draws = protoss_research_state(s, ctx)
        if not draws or draws[0]["id"] != draw_id:
            return False
        options = [candidate for candidate in draws[0]["order"] if candidate in remaining][:3]
        if sample not in options:
            return False
        data["protoss_per_victory"] = True
        data.setdefault("protoss_unlocked", []).append(sample)
        data["protoss_draws"] = protoss_queue(draws[1:], remaining - {sample})
        return True

    return transaction(s, ctx, change)


def choose_plague(s, ctx, choice):
    if not enabled(ctx) or choice not in PLAGUES:
        return False

    def change():
        lab(s, ctx)["plague"] = choice
        return True

    return transaction(s, ctx, change)


def pending_ascensions(s, ctx):
    if not enabled(ctx):
        return 0
    data = records(s, ctx).get("stukov_lab", {})
    level = hero_level(s, ctx)
    return sum(level >= required and data.get(key) not in options
               for key, required, _, options in ASCENSION_TIERS)


def choose_ascension(s, ctx, tier, choice):
    if not enabled(ctx) or not 0 <= tier < len(ASCENSION_TIERS):
        return False
    key, required, _, choices = ASCENSION_TIERS[tier]
    if choice not in choices:
        return False

    def change():
        data = lab(s, ctx)
        if hero_level(s, ctx) < required or data.get(key) in choices:
            return False
        data[key] = choice
        return True

    return transaction(s, ctx, change)


def hero_progress(level, data):
    plague = data.get("plague")
    if plague not in PLAGUES:
        plague = "disease"
    tier = sum(level >= required for required, _ in HERO_STAGES)
    return plague, tier


def capacity(s, ctx):
    from slay_stukov_hero import specs

    data = lab(s, ctx)
    purchases = s.state(ctx).get("purchases", {})
    techs = sum(purchases.get(name, 0) for name, row in specs().items() if row["kind"] == "ability")
    point_skills=records(s,ctx).get('commander',{}).get('training',{}).get('stukov',{}).get('native',[])
    techs -= sum(1 for name in point_skills if purchases.get(name,0)>0)
    # Preserve the capacity already bought in older journeys without granting an Overlord upgrade.
    techs += int(purchases.get("slay_stukov_hero::K5ImprovedOverlords", 0) > 0)
    ascensions = sum(data.get(key) in choices for key, _, _, choices in ASCENSION_TIERS)
    ascensions += int(hero_level(s, ctx) >= PRIMAL_LEVEL)
    # Graft costs are stored in half points to preserve existing save values.
    return 2 * (5 + techs + 5 * ascensions)


LEGACY_HOSTS = {
    "Infested Marine": ("marine", "被感染的陆战队员"),
    "stukov_heart::unit::StukovCivilian": ("civilian", "被感染的平民"),
    "stukov_heart::unit::InfestedReaper": ("reaper", "被感染的收割者"),
    "stukov_heart::unit::InfestedMarauder": ("marauder", "被感染的劫掠者"),
    "Aberration": ("aberration", "畸变体"),
    "stukov_heart::unit::InfestedVulture": ("vulture", "被感染的秃鹫"),
    "Infested Diamondback": ("diamondback", "被感染的响尾蛇战车"),
    "stukov_heart::unit::InfestedRaven": ("raven", "被感染的铁鸦"),
    "Infested Liberator": ("liberator", "被感染的解放者"),
    "Infested Banshee": ("banshee", "被感染的女妖"),
    "stukov_heart::unit::InfestedBattlecruiser": ("battlecruiser", "被感染的战列巡航舰"),
}


@lru_cache(maxsize=1)
def legacy_grafts():
    from slay_stukov_heart_products import legacy_strain_names, specs

    rows = specs()
    variants = {}
    for name in legacy_strain_names():
        row = rows[name]
        requirements = row["requires_any"]
        host, title = next(LEGACY_HOSTS[unit] for unit in requirements if unit in LEGACY_HOSTS)
        variants["legacy::" + name] = (host, title, name, requirements, row)
    return variants


def sample_inventory(owned, data):
    saved = data.get("cultivated")
    if saved is None:
        recipes = graft_recipes()
        equipped = Counter(choice if choice in legacy_grafts() else recipes[choice][1]
                           for host, choice in data.get("loadout", {}).items()
                           if choice in recipes and recipes[choice][0] == host)
        old_samples = set(data.get("samples", ())) | {
            sample for sample, unit in OLD_DONORS.items() if equipped[sample] and owned.get(unit, 0) > 0
        } | {
            sample for sample, (_, _, name, _, _) in legacy_grafts().items()
            if owned.get(name, 0) > 0
        }
        saved = {sample: max(1, equipped[sample]) for sample in old_samples}
    inventory = Counter()
    for sample, count in saved.items():
        if sample in legacy_grafts():
            sample = legacy_donor(sample)
        if sample in SAMPLE_NAMES:
            inventory[sample] += count
    return inventory


def sample_requirement(sample):
    return next(race for race, donors in SAMPLE_RACES.items() if sample in donors), SAMPLE_COSTS[sample]


def sample_icon(sample):
    return SAMPLE_ICONS.get(sample) or next(
        GRAFT_ICONS[key] for key, (_, donor, _, _) in GRAFTS.items() if donor == sample
    )


def culture_lock(owned, data, picks, inventory, sample, race):
    # Previously cultivated inventory is a permanent permission on old saves.
    if sample == "larva" or inventory[sample] > 0:
        return ""
    if race == "protoss":
        return "" if sample in data.get("protoss_unlocked", ()) else "每通过一关有星灵敌军的任务，可解锁一项星灵嫁接研究"
    if sample in data.get("wild_specimens", ()) or any(
        donor == sample and (host in picks or owned.get(WILD_HOSTS[host], 0))
        for host, donor in WILD_DONOR_HOSTS.items()
    ):
        return ""
    if any(owned.get(unit, 0) > 0 for unit in DONOR_UNITS[sample]):
        return ""
    if sample in WILD_DONORS:
        return f"需要先招募{SAMPLE_NAMES[sample]}"
    return f"需要拥有{SAMPLE_NAMES[sample]}"


def cultivation_blocker(owned, data, picks, inventory, sample, race, cost, limit):
    locked = culture_lock(owned, data, picks, inventory, sample, race)
    if locked:
        return locked
    if inventory[sample] >= limit:
        return "已培育足够份数"
    balance = data.get("raw_samples", {}).get(race, 0)
    return f"还缺 {cost - balance} 份{RACES[race]}原始样本" if balance < cost else ""


def legacy_title(row):
    title = row["name"]["zhCN"].split("（", 1)[0].strip()
    for suffix in ("嫁接", "变种", "品系", "菌株", "变体"):
        if title.endswith(suffix):
            title = title.removesuffix(suffix).rstrip()
            break
    return title + "嫁接"


def legacy_donor(key):
    return LEGACY_DONORS[key.removeprefix("legacy::").removeprefix("stukov_heart::upgrade::")]


def grant_legacy_samples(s, ctx, samples):
    data = lab(s, ctx)
    inventory = sample_inventory(s._logic_owned_item_counts(ctx), data)
    for sample in map(legacy_donor, samples):
        inventory[sample] = max(1, inventory[sample])
    data["cultivated"] = dict(inventory)


def graft_recipes():
    return {
        **GRAFTS,
        **{key: (host, legacy_donor(key), None, 0) for key, (host, *_) in legacy_grafts().items()},
    }


def available_host(owned, choice, unit):
    legacy = legacy_grafts().get(choice)
    if legacy is not None:
        return any(owned.get(required, 0) > 0 for required in legacy[3])
    return unit is None or owned.get(unit, 0) > 0


def active_grafts(owned, data, maximum):
    samples = sample_inventory(owned, data)
    result = {}
    recipes = graft_recipes()
    for slot, choice in data.get("loadout", {}).items():
        if choice not in recipes:
            continue
        host, sample, unit, cost = recipes[choice]
        if slot == host and cost <= maximum and samples[sample] > 0 and available_host(owned, choice, unit):
            result[host] = choice
            samples[sample] -= 1
            maximum -= cost
    return result


def free_grafts(ctx):
    from slay_developer_mode import enabled as developer_shop
    return developer_shop(ctx)


def configured_grafts(s, ctx, owned, data):
    if free_grafts(ctx) and "developer_loadout" in data:
        recipes = graft_recipes()
        return {slot: choice for slot, choice in data["developer_loadout"].items()
                if choice in recipes and recipes[choice][0] == slot}
    return active_grafts(owned, data, capacity(s, ctx))


def equip(s, ctx, host, choice):
    if not enabled(ctx):
        return False
    recipes = graft_recipes()
    if choice is None and not any(recipe[0] == host for recipe in recipes.values()):
        return False
    if choice is not None and (choice not in recipes or recipes[choice][0] != host):
        return False

    def change():
        data = lab(s, ctx)
        owned = s._logic_owned_item_counts(ctx)
        loadout = configured_grafts(s, ctx, owned, data)
        if free_grafts(ctx):
            if choice is None:
                loadout.pop(host, None)
            else:
                loadout[host] = choice
            data["developer_loadout"] = loadout
            return True
        inventory = sample_inventory(owned, data)
        specimens = {donor for slot, donor in WILD_DONOR_HOSTS.items() if slot in loadout}
        if choice is None:
            loadout.pop(host, None)
        else:
            _, sample, unit, _ = recipes[choice]
            if not available_host(owned, choice, unit):
                return False
            loadout[host] = choice
            equipped = Counter(recipes[item][1] for item in loadout.values())
            if equipped[sample] > inventory[sample]:
                return False
        if sum(recipes[item][3] for item in loadout.values()) > capacity(s, ctx):
            return False
        data["cultivated"] = dict(inventory)
        data["loadout"] = loadout
        if choice is not None and host in WILD_DONOR_HOSTS:
            specimens.add(WILD_DONOR_HOSTS[host])
        if specimens:
            data["wild_specimens"] = sorted(specimens | set(data.get("wild_specimens", ())))
        return True

    return transaction(s, ctx, change)


def cultivate(s, ctx, sample):
    if not enabled(ctx) or sample not in SAMPLE_COSTS:
        return False
    race, cost = sample_requirement(sample)

    def change():
        data = lab(s, ctx)
        owned = s._logic_owned_item_counts(ctx)
        inventory = sample_inventory(owned, data)
        slots = {host for host, donor, _, _ in graft_recipes().values() if donor == sample}
        if cultivation_blocker(owned, data, active_grafts(owned, data, capacity(s, ctx)), inventory, sample, race, cost, len(slots)):
            return False
        data["raw_samples"][race] -= cost
        inventory[sample] += 1
        data["cultivated"] = dict(inventory)
        return True

    return transaction(s, ctx, change)


def snapshot(s, ctx):
    data = lab(s, ctx)
    owned = s._logic_owned_item_counts(ctx)
    picks = configured_grafts(s, ctx, owned, data)
    inventory = sample_inventory(owned, data)
    raw = data.get("raw_samples", {})
    level = hero_level(s, ctx)
    recipes = graft_recipes()
    legacy = legacy_grafts()
    free_mode = free_grafts(ctx)
    # Trial equipment never reserves or unlocks specimens in the regular lab.
    regular = active_grafts(owned, data, capacity(s, ctx)) if free_mode else picks
    equipped = Counter(recipes[key][1] for key in regular.values())
    used = sum(recipes[key][3] for key in picks.values())
    maximum = capacity(s, ctx)
    hosts = []
    host_names = {**HOST_NAMES, **{host: title for host, title, *_ in legacy.values()}}
    addon_producers = {"ghost": "感染兵营", "hellbat": "感染重工厂", "cyclone": "感染重工厂", "viking": "感染星港"}
    compatible = {sample: list(dict.fromkeys(host for host, donor, _, _ in recipes.values() if donor == sample))
                  for sample in SAMPLE_NAMES}
    samples = []
    for sample, name in SAMPLE_NAMES.items():
        race, cost = sample_requirement(sample)
        samples.append({
            "id": sample, "name": name, "icon": sample_icon(sample), "race": race, "raceName": RACES[race],
            "owned": inventory[sample], "equipped": equipped[sample], "cost": cost,
            "unlocked": not culture_lock(owned, data, regular, inventory, sample, race),
            "reason": cultivation_blocker(owned, data, regular, inventory, sample, race, cost, len(compatible[sample])),
            "hosts": [{"id": host, "name": host_names[host]} for host in compatible[sample]],
        })
    for host, name in host_names.items():
        options = []
        for key, (slot, sample, unit, load) in recipes.items():
            if slot != host:
                continue
            current = picks.get(host)
            room = maximum - used + (recipes[current][3] if current else 0)
            variant = legacy.get(key)
            host_ready = available_host(owned, key, unit)
            # Switching recipes on this host can reuse its currently equipped copy.
            reuses_sample = current is not None and current != key and recipes[current][1] == sample
            free = inventory[sample] - equipped[sample] + int(reuses_sample)
            required_host = name
            if variant is None:
                label, description = GRAFT_COPY[key]
                if host in addon_producers:
                    description += f"需在带科技实验室的{addon_producers[host]}训练。"
                icon = GRAFT_ICONS[key]
            else:
                row = variant[4]
                label = legacy_title(row)
                description = row["description"]["zhCN"]
                if host == "battlecruiser":
                    icon = f"{EXPERIMENT_ICONS}/btn-unit-infested-battlecruiser_{sample}.png"
                else:
                    icon = f"{EXPERIMENT_ICONS}/btn-unit-graft-{host}{sample.replace('_', '')}.png"
                alternatives = {"Raven": "铁鸦", "stukov_heart::unit::SICivilianStructure": "被感染的移民营"}
                required_host = "或".join(LEGACY_HOSTS[unit][1] if unit in LEGACY_HOSTS else alternatives[unit]
                                          for unit in variant[3])
            options.append({
                "id": key, "name": label, "description": description,
                "sample": SAMPLE_NAMES[sample], "sampleId": sample, "sampleIcon": sample_icon(sample), "host": required_host,
                "hostReady": host_ready,
                "icon": icon, "load": load, "selected": current == key,
                "free": free,
                "reason": "" if free_mode else f"需要宿主 {required_host}" if not host_ready else
                          ("缺少可用样本" if free == 0 else "容量不足" if load > room else ""),
            })
        hosts.append({"id": host, "name": name, "icon": HOST_ICONS.get(host, options[0]["icon"]),
                      "ready": any(option["hostReady"] for option in options), "options": options})
    plague, tier = hero_progress(level, data)
    from slay_stukov_hero import HERO_LEVEL_CAP

    ascensions = []
    for key, required, title, choices in ASCENSION_TIERS:
        selected = data.get(key)
        ascensions.append({
            "title": title,
            "level": required,
            "available": level >= required and selected not in choices,
            "options": [{"id": name_key, "name": name, "description": description, "icon": icon,
                         "selected": name_key == selected}
                        for name_key, (_, name, description, icon) in choices.items()],
        })
    hero = {
        "tier": tier, "level": level, "levelCap": HERO_LEVEL_CAP,
        "ascensions": ascensions,
        "plagues": [{"id": key, "name": name, "description": description, "icon": icon, "selected": key == plague}
                     for key, (_, name, description, icon) in PLAGUES.items()],
        "stages": [{"level": required, "name": name} for required, name in HERO_STAGES],
        "primal": {
            "level": PRIMAL_LEVEL, "unlocked": level >= PRIMAL_LEVEL,
            "name": "原始斯托科夫", "icon": f"{EXPERIMENT_ICONS}/btn-hero-infested-primal_stukov.png",
            "description": "施放病毒飞升时进入原始形态，释放持续15秒的终极瘟疫光环。"
                           + PRIMAL_PLAGUES[plague],
        },
    }
    remaining = protoss_remaining(data, inventory)
    draws = _research_queue(ctx, data, remaining)
    research = None
    if draws:
        options = [sample for sample in draws[0]["order"] if sample in remaining][:3]
        research = {"id": draws[0]["id"], "pending": len(draws), "options": [
            {"id": sample, "name": SAMPLE_NAMES[sample] + "嫁接",
             "icon": sample_icon(sample),
             "hosts": list(dict.fromkeys(host_names[host] for host, donor, _, _ in recipes.values() if donor == sample))}
            for sample in options
        ]}
    progress = ({"current": int(bool(draws)),
                 "required": PROTOSS_RESEARCH_VICTORIES}
                if remaining else None)
    return {"freeGrafts": free_mode, "used": used, "capacity": maximum, "hosts": hosts, "samples": samples, "hero": hero,
            "protossResearch": research, "protossResearchProgress": progress,
            "rawSamples": [{"id": race, "name": name + "原始样本", "count": raw.get(race, 0)}
                           for race, name in RACES.items()]}


def _graft_digits(hosts, picks):
    return "".join(
        str(next((i for i, option in enumerate(host["options"], 1)
                  if option["id"] == picks.get(host["id"])), 0))
        for host in hosts
    )


def freeze(s, ctx, mid):
    if not enabled(ctx):
        return
    from slay_gear_rules import launch_mission, mission_scope

    data = lab(s, ctx)
    scope = mission_scope(s, ctx, mid)
    battles = data.setdefault("battles", {})
    key = str(mid)
    previous = battles.get(key)
    if previous and previous["scope"] == scope:
        return
    owned = s._logic_owned_item_counts(ctx)
    picks = configured_grafts(s, ctx, owned, data)
    tank = {"tank_immortal": "1", "tank_swarm_host": "2"}.get(picks.get("tank"), "0")
    level = hero_level(s, ctx)
    plague, tier = hero_progress(level, data)
    if level >= PRIMAL_LEVEL:
        tier += 1
    ascensions = "".join(
        choices[data[key]][0] if data.get(key) in choices else "0"
        for key, _, _, choices in ASCENSION_TIERS
    )
    battles[key] = {
        "scope": scope,
        "roster": roster_bits(owned, picks),
        "enemy_races": list(enemy_races(ctx, mid, launch_mission(ctx, mid))),
        "sample_count": sample_count(s, ctx, mid),
        "packet": f'{int(picks.get("marine") == "marine_zealot")}{tank}{int(picks.get("camp") == "karak_adept")}',
        "hero": f"{PLAGUES[plague][0]}{tier}",
        "ascension": ascensions,
        "legacy_strains": [legacy_grafts()[key][2] for key in picks.values() if key in legacy_grafts()],
        "wild": _graft_digits(_WILD_DATA["hosts"], picks),
        "combat": _graft_digits(_COMBAT_DATA["hosts"], picks),
        "worker": _graft_digits(_WORKER_DATA["hosts"], picks),
        "goliath": _graft_digits([_COMBAT_DATA["goliath"]], picks),
    }


def native_legacy_strains(s, ctx, mid):
    if not enabled(ctx):
        return None
    from slay_gear_rules import mission_scope

    battle = lab(s, ctx).get("battles", {}).get(str(mid), {})
    if battle.get("scope") == mission_scope(s, ctx, mid):
        # Old frozen missions keep their original production state on retry.
        return battle.get("legacy_strains")
    picks = configured_grafts(s, ctx, s._logic_owned_item_counts(ctx), lab(s, ctx))
    variants = legacy_grafts()
    return [variants[key][2] for key in picks.values() if key in variants]


def roster_bits(owned, picks):
    return "".join(
        "1" if owned.get(key, 0) and slot not in picks else "0"
        for slot, key in (*WILD_HOSTS.items(), *NEW_INFECTED_HOSTS.items())
    )


def roster_command(s, ctx, mid):
    from slay_gear_rules import mission_scope
    from slay_stukov_heart_products import commander_selected

    if not commander_selected(ctx.slay_config):
        return []
    owned = s._logic_owned_item_counts(ctx)
    data = lab(s, ctx) if enabled(ctx) else {}
    battle = data.get("battles", {}).get(str(mid), {})
    if battle.get("scope") == mission_scope(s, ctx, mid) and "roster" in battle:
        return [f'?SlayStukovRoster {battle["roster"]}']
    picks = configured_grafts(s, ctx, owned, data) if enabled(ctx) else {}
    return [f"?SlayStukovRoster {roster_bits(owned, picks)}"]


def native_commands(s, ctx, mid):
    return _native_graft_commands(s, ctx, mid) + roster_command(s, ctx, mid)


def _native_graft_commands(s, ctx, mid):
    if not enabled(ctx):
        return []
    from slay_gear_rules import mission_scope

    battle = lab(s, ctx).get("battles", {}).get(str(mid), {})
    if battle.get("scope") != mission_scope(s, ctx, mid):
        return []
    hero = battle.get("hero", "11")
    ascension = battle.get("ascension", "").ljust(len(ASCENSION_TIERS), "0")
    packet = f'{battle["packet"]}{hero}{ascension}'
    if "worker" in battle:
        goliath = battle.get("goliath", "0")
        if goliath in ("1", "2"):
            return [f'?SlayStukovLab 11 {packet}{battle["wild"]}{battle["combat"]}{battle["worker"]}{goliath}']
        version = 9 if len(battle["worker"]) == 1 else 10
        return [f'?SlayStukovLab {version} {packet}{battle["wild"]}{battle["combat"]}{battle["worker"]}']
    if "combat" in battle:
        return [f'?SlayStukovLab 8 {packet}{battle["wild"]}{battle["combat"]}']
    if "wild" in battle:
        return [f'?SlayStukovLab 7 {packet}{battle["wild"]}']
    return [f'?SlayStukovLab 6 {packet}']


def install(s):
    from slay_performance import invalidate, persist_batch

    commit_mission = s.commit_mission

    @wraps(commit_mission)
    def commit(ctx, mid):
        if not enabled(ctx):
            return commit_mission(ctx, mid)

        before = copy.deepcopy(s.state(ctx))
        try:
            with persist_batch(s, ctx, require_save=True):
                if not commit_mission(ctx, mid):
                    ctx.slay_state = before
                    return False
                freeze(s, ctx, mid)
                s._persist_state(ctx)
        except Exception as error:
            ctx.slay_state = before
            invalidate(ctx)
            if not isinstance(error, OSError):
                raise
            notice = getattr(ctx, "gui_error", None)
            if notice:
                notice("航线", "未能保存本关的嫁接配置，请重试。")
            return False
        return True

    s.commit_mission = commit
