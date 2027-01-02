"""Rebuild the 2.2 offline Wiki from the same installed registries as the launcher."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
ARCH = ROOT / "runtime/Runtime/Archipelago"
ASSETS = ARCH / "slay_assets"
WIKI = ASSETS / "wiki"
SETUP = ROOT / "apps/web/src/screens/setup"
# Never load the player's language, journey, settings or current unlocks.
SANDBOX = tempfile.TemporaryDirectory(prefix="spire-wiki-")
os.environ["SLAY_DATA_DIR"] = SANDBOX.name
sys.dont_write_bytecode = True
sys.path.insert(0, str(ARCH))
from worlds.sc2 import slay_the_starcraft as s
from BaseClasses import ItemClassification
from slay_zhcn import tr
from slay_assets_resolver import local_item_icon, effect_icon
import slay_adventure_gear as gear
import slay_balance as balance
import slay_boss_factors as boss
import slay_commanders as cmd
import slay_coop_mutators as coop
import slay_dehaka_genetics as primal
import slay_events as events
from slay_event_rewards import CREDIT_MULTIPLIER, scale_credits
import slay_item_quality as quality
import slay_kerrigan_catalog as swarm
import slay_kerrigan_army as army
import slay_legendary_research as legendary
import slay_night_supplies as supplies
import slay_raynor_bar as bar
import slay_raynor_bounty as bounty
import slay_relic_catalog50 as expansion
import slay_seven as seven
import slay_zerg_research as zerg

SECTIONS = dict(mechanics="玩法指南", commanders="指挥官", units="单位与建筑", tech="科技与升级",
                relics="遗物", supports="支援品", blessings="祝福", mutations="突变因子",
                bosses="首领与悬赏", events="随机事件", contacts="游骑兵人脉",
                swarm="利维坦", skills="点数商店技能", primal="器官与基因")
RACES = dict(terran="人类", protoss="星灵", zerg="异虫", any="通用")
COMMANDERS = {k: v["zh"] for k, v in cmd.COMMANDERS.items()}
PRESETS = json.loads((SETUP/"presets.json").read_text("utf8"))
VERSION = json.loads((ROOT/"apps/web/package.json").read_text("utf8"))["version"].removesuffix(".0")
TABLE = s._item_table()
ROWS = {}
ICONS = {}
MISSING = []
EXCLUDED = []
ALIASES = {"Hellion (Hellbat)", "Hellbat", "Hellbat (Hellion Morph)"}
EVOLUTIONS = {"rusty_pocket_watch": "gilded_pocket_watch", **expansion.EVOLUTIONS}
ACTS = [zh for _, zh in gear.ACTS]
SEVEN_GROUP = "七咒专属"
SEVEN_BOONS = {
    "plunder": ("掠夺", "检查点发放的军费翻倍。关卡胜利的军费仍按 80% 结算。", "btn-tips-armory"),
    "tenacity": ("坚韧", "每场战斗每 30 秒积攒 1 次守护之壳，次数无上限。己方单位和建筑共用次数。选中任意已完工的主基地，可查看剩余次数。受到致命伤害时消耗 1 次，保留 1 点生命并无敌 4 秒。与亚顿之矛的守护之壳独立生效。", "btn-ability-spearofadun-guardianshell"),
    "fortune": ("时运", "普通商店初始提供 10 个科技栏位、4 个遗物栏位和 6 个支援品栏位。无法再获得普通商店的扩栏科技。", "btn-building-terran-supplydepot"),
}


def clean(text):
    text = re.sub(r"<n\s*/>", "\n", str(text or ""), flags=re.I)
    text = re.sub(r"</?(?:c|s|font|b|i)(?:\s+[^<>]*)?>|\[/?(?:color|size|b|i)(?:=[^\]]*)?\]", "", text)
    return re.sub(r"\n{3,}", "\n\n", text.replace("\r", "")).strip()


def image(source):
    if not source:
        return ""
    path = Path(source)
    if not path.is_absolute():
        path = ASSETS / str(source).removeprefix("slay_assets/")
    if not path.is_file():
        MISSING.append(path.name)
        return ""
    if not path.resolve().is_relative_to(ARCH) and not path.resolve().is_relative_to(CONTACT_ART):
        raise ValueError(path)
    folder = path.parent.name if path.parent.name in ("effects", "events", "commanders", "contacts") else "icons"
    key = "assets/" + folder + "/" + path.name
    if key in ICONS and ICONS[key] != path and ICONS[key].read_bytes() != path.read_bytes():
        key = "assets/icons/" + path.parent.parent.name + "-" + path.name
    ICONS[key] = path
    return key


def add(section, identifier, name, text, group, icon="", *, race="", grade=None, alias="", **extras):
    key = section + ":" + identifier
    if key in ROWS:
        raise ValueError("duplicate " + key)
    row = {"id": key, "name": clean(name), "description": clean(text), "group": group, "section": section}
    if icon and (src := image(icon)):
        row["icon"] = src
    if grade is not None:
        row["quality"] = quality.QUALITIES[grade][1]
    if race:
        row["race"] = race
    if alias and "::" not in alias and alias != row["name"]:
        row["alias"] = alias
    row.update(extras)
    ROWS[key] = row
    return row


def relate(row, title, dest, reverse=None):
    if dest not in ROWS:
        return
    def append(r, label, target):
        items = r.setdefault("links", {}).setdefault(label, [])
        if target not in items:
            items.append(target)
    append(row, title, dest)
    if reverse:
        append(ROWS[dest], reverse, row["id"])


def section_rows(section):
    results = [r for r in ROWS.values() if r["section"] == section]
    if section == "skills":
        # A native skill can also be a technology. Keep a single searchable record.
        results.extend(dict(r, section=section, group=r["trainingGroup"])
                       for r in ROWS.values() if "trainingGroup" in r)
    return results


def label(n):
    return cmd.RECRUIT_LABELS.get(n) or clean(tr(s.shop_entry_display_name(n)))


def roster():
    for cid, c in cmd.COMMANDERS.items():
        members = list(cmd.recruit_roster(s, cid))
        if cid == "dehaka":
            members = [u["item"] for u in primal.starting_units()+primal.shop_units()]
        yield cid, tuple(dict.fromkeys(members + list(cmd.starting_units(c)) + list(cmd.starting_defenses(c))))


ROSTERS = dict(roster())
UNIT_NAMES = set().union(*ROSTERS.values())
FACILITIES = {cid: set(cmd.facility_catalog(s, cid)) for cid in COMMANDERS}
CATEGORIES = {"Kerrigan":"凯瑞甘", "Spear of Adun":"亚顿之矛", "Stukov":"斯托科夫",
              "Iron Nest Command Post":"铁巢指挥所", "Mercenaries":"佣兵", "Dehaka":"德哈卡",
              "Nova":"诺娃", "Evolution Management":"进化管理"}


def eligible(n, item):
    if n in ALIASES or n in s.RETIRED_STORE_RESEARCH or s._is_deprecated_item(n, item):
        return False
    if item is None:
        return not balance.removed(n)
    if "key" in item.type.display_name.lower() or item.classification & ItemClassification.trap:
        return False
    if n in UNIT_NAMES:
        return True
    if balance.removed(n) or n in s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS | s.REDUNDANT_WAR_COUNCIL_UPGRADE_ITEMS:
        return False
    if n in s.PROTOSS_WAR_COUNCIL_ITEMS or item.type.display_name.lower().startswith("war council"):
        return False
    return n not in ("Nothing", s.KERRIGAN_PRIMAL_FORM_ITEM)


def item_rows():
    parents = {}
    from xml.etree import ElementTree
    larva = ElementTree.parse(ARCH/"slay_stukov_experiments/Base.SC2Data/GameData/LarvaAdvancedMorphs.xml")
    morphs = {}
    for train in larva.findall(".//InfoArray"):
        n = {"Lurker":"Lurker","Impaler":"Impaler","BroodLord":"Brood Lord","Viper":"Viper",
             "DevourerSCBW":"Devourer","GuardianSCBW":"Guardian"}[train.find("Unit").get("value")[3:]]
        req = train.find("Button").get("Requirements")
        nodes = {r.get("index"):r.get("Link") for r in larva.findall(f"./CRequirement[@id='{req}']/NodeArray")}
        if nodes["Show"].startswith("AP_CountUpgrade"):
            building = "潜伏者巢穴" if "LurkerDen" in nodes["Use"] else "巨型尖塔"
            morphs[n] = f"解锁{label(n)}并建成{building}后，可在幼虫的「高级变异」中直接孵化（{train.get('Time')} 秒）。"
    for n in [*TABLE, *sorted(set(s.PROGRESSION_DISPLAY_NAMES) - TABLE.keys())]:
        data = TABLE.get(n)
        if not eligible(n, data):
            continue
        cat = s.shop_category_for_item(n)
        race = RACES.get(s._item_race_key(n), "通用")
        title, desc = label(n), clean(tr(s.shop_entry_description(n)))
        if not title or not desc or "::" in title or "::" in desc:
            EXCLUDED.append(n)
            continue
        pic = local_item_icon(n, str(s.shop_entry_icon(n) or ""))
        if cat in ("Primal Organs", "Primal Genes"):
            add("primal", n, title, desc, "器官" if cat == "Primal Organs" else "基因", pic,
                grade=quality.grade(s, n))
            continue
        is_unit = n in UNIT_NAMES or balance.unit(s, n) or n in s.DEFENSIVE_STRUCTURE_ITEMS or cat.endswith(" Units")
        if is_unit:
            if n in morphs:
                desc = "\n".join([line for line in desc.splitlines() if "高级变异" not in line]+[morphs[n]])
            faction = cmd.family(s, n)
            kind = ("防御建筑" if n in s.DEFENSIVE_STRUCTURE_ITEMS else
                    "侦测单位" if n in s.DETECTOR_ITEMS else "皇家卫队" if n in s.ROYAL_GUARD_UNIT_ITEMS else
                    "佣兵" if s._is_mercenary_unit(n, data) or n in s.PROTOSS_MERCENARY_ITEMS else
                    "原始异虫" if cat == "Primal Units" else
                    cmd.FACTIONS[faction][1] if faction in cmd.FACTIONS else "常规单位")
            add("units", n, title, desc, kind, pic, race=race, alias=n)
            continue
        group = CATEGORIES.get(cat, "佣兵契约" if cat=="Mercenary Contracts" else None)
        if n == zerg.PERCEPTION:
            group = "凯瑞甘"
        if not group:
            group = ("通用科技" if cat=="General Upgrades" else
                     "渐进式科技" if n.startswith("Progressive ") else
                     "单位科技" if s._is_unit_specific_upgrade(n, TABLE) else "种族科技")
        row = add("tech", n, title, desc, group, pic, race=race, grade=quality.grade(s,n), alias=n)
        required = set(s._unit_specific_parent_names(n, TABLE)) if data or n in s.COLOSSUS_TECH else set()
        if n in cmd.BUILDING_TECH:
            required.add(cmd.BUILDING_TECH[n])
        if n in legendary.ROWS:
            required.update(legendary.parents(s, n))
        if n in zerg.ROWS:
            required.update(zerg.ROWS[n]["parents"])
        parents[n] = required
        # Special facilities and commander currencies do not use the general technology price table.
        if cat.endswith(" Upgrades") and not cmd.facility_exclusive(s,n):
            prices = [balance.base_price(s,n,SimpleNamespace(slay_config={"difficulty_preset":i}))
                      for i in (0,4)]
            if all(prices):
                row["prices"] = prices
        cap = (balance.mercenary_cap(s,n) if n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS else
               s._duplicate_owned_cap(n, data) if data else 1)
        if cap and cap > 1:
            row["facts"] = [["叠加上限", str(cap)]]
            if n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
                row["facts"].append(["雷诺上限", str(balance.mercenary_cap(s,n,SimpleNamespace(
                    slay_config={"commander_mode":True,"commander_id":"raynor","game_mode":"expedition"})))])
    for n, refs in parents.items():
        row = ROWS["tech:"+n]
        for p in sorted(refs):
            relate(row, "关联单位", "units:"+p, "关联科技")


def gear_rows():
    catalog = gear.gear_catalog()
    for group, prefix, section in (("relic",gear.RELIC,"relics"),("potion",gear.POTION,"supports")):
        for k,v in catalog[group].items():
            if v.get("disabled") or v.get("retired"):
                continue
            if group == "relic":
                if k not in EVOLUTIONS.values() and not gear.developer_relic_allowed(k):
                    continue
                tag = ("蜕变结果" if k in EVOLUTIONS.values() else "可蜕变" if k in EVOLUTIONS else
                       "指挥官初始" if v.get("mechanics",{}).get("commander_relic") else
                       "事件限定" if v.get("event_only") else "开局馈赠" if v.get("initial_only") else
                       "指挥官专属" if v.get("commanders") else "常规遗物")
            else:
                if not v.get("native_consumable"):
                    continue
                tag = ("游骑兵酒馆" if v.get("cantina") else "指挥官专属" if k=="combat_5" or
                       v.get("commanders") or v.get("commander_specialty") else "战斗支援")
            full = prefix+k
            desc = gear.effect_description(s,full) or v.get("description",{}).get("zhCN")
            races = [RACES[r] for r in sorted(gear._entry_races(v)) if r in RACES]
            if v.get("commander") and group=="potion":
                tag="指挥官专属"
            if v.get("nightmare_only"):
                tag = SEVEN_GROUP
            row = add(section,k,gear.title(s,full),desc,tag,gear.icon_path(full),
                      race=" / ".join(races),grade=quality.grade(s,full),alias=v["name"].get("enUS"))
            if group == "relic" and tag == "蜕变结果":
                row.pop("quality",None)
            if (group == "potion" and tag in ("战斗支援", SEVEN_GROUP)) or (group=="relic" and gear.shop_relic_allowed(k)):
                row["facts"] = [["基础军费",str(gear.gear_price(s,full))]]
            if tag == SEVEN_GROUP:
                facts = row.setdefault("facts", [])
                facts.insert(0, ["获取条件","启用七咒之梦魇"])
                if group == "potion":
                    number = int(v["native_consumable"].split("::")[-1])
                    cast = ("一键施放" if v["target"] == "instant" else
                            "指定位置，需有视野" if number in supplies.VISION else "指定位置，无需视野")
                    facts.append(["施放方式",cast])
            for cid in (["raynor"] if k=="combat_5" else v.get("commanders",[]) or [v.get("commander","")]):
                relate(row, "所属指挥官", "commanders:"+cid, "专属"+SECTIONS[section])
    for source, dest in EVOLUTIONS.items():
        relate(ROWS["relics:"+source],"蜕变结果","relics:"+dest,"蜕变来源")


def factors():
    for key, (title, desc, icon) in SEVEN_BOONS.items():
        add("blessings", "nightmare_"+key, title, desc, SEVEN_GROUP, "icons/"+icon+".png",
            facts=[["获取方式","开启七咒之梦魇时同时获得三项祝福"]])
    localized = {k:(zh,desc) for k,_,_,zh,_,_,desc in coop.ALL_MUTATORS}
    for section, values in (("blessings",s.BLESSING_SEVERITY),("mutations",s.GOLDEN_GOOSE_MUTATIONS)):
        # Some mutators are registered from a set. Keep the same output across Python processes.
        for k, sev in sorted(values.items(),key=lambda pair: (int(pair[1]),pair[0])):
            if k in boss.FACTORS:
                continue
            en = s.EFFECT_DISPLAY_NAMES[k]
            name, desc = localized.get(k, (tr(en), tr(s.EFFECT_DESCRIPTIONS[k])))
            add(section,k,name,desc,"强度 "+str(sev) if section=="blessings" else "严重度 "+str(sev),
                effect_icon(k),alias=en)
    for k in boss.FACTORS:
        definition = boss.FACTOR_DEFINITIONS[k]
        group = "环境因子" if k in boss.ENVIRONMENT_FACTORS else "单位因子" if k in boss.UNIT_FACTORS else "首领因子"
        facts = [["严重度",str(definition["severity"])]]
        maps = {boss.COURT:"最终审判",boss.TRINITY:"背水一战",boss.HOST:"救赎之战、虚空终章三关"}
        if k in maps:
            facts.append(["适用关卡",maps[k]])
        if k==boss.LAST_BASTION:
            facts.append(["排除关卡","救赎之战、虚空终章三关"])
        row = add("bosses",k,definition["zh_name"],definition["zh_description"],group,
                  definition["icon_asset"],alias=definition["name"],facts=facts)
        if k in boss.UNIT_FACTORS:
            stats, mechanics, tactic = UNIT_GUIDES[k]
            facts.extend(stats)
            row["details"] = [["战斗机制", mechanics], ["弱点与对策", tactic]]


UNIT_GUIDES = {
    boss.MAD: (
        [["移动方式","地面"], ["生命","20000"], ["引爆距离","距开局主基地 15.6 格内"]],
        "沿路喷吐酸液。距离和生命两项条件只要满足一项就开始倒计时。若由半血触发，30 秒内平均每秒至少要打掉 334 点生命。",
        "在基地外围提前截击。接近半血时先让增援就位，留好兴奋剂和爆发技能。若输出不足，倒计时结束前拉走爆心附近的部队。"),
    boss.TARRASQUE: (
        [["移动方式","地面"], ["生命","10000"], ["护甲","13"], ["吞噬","生命低于 4000 时可用"]],
        "吞噬在蓄力后连续判定 3 次。头槌冷却 15 秒，甲壳冷却 20 秒，尖刺爆发冷却 10 秒，穿刺冷却 1 秒。",
        "用高单发伤害的远程部队穿甲，分两翼输出。压到四成血前把前排撤退路线让出来，看到警示后退到 8 格外，等第 3 次吞噬结束再回攻。"),
    boss.DEHAKAS_PACK: (
        [["首波","基地就绪后 3 分钟"], ["英雄登场","第 7 分钟起每 3 分钟检查一次，阵亡后再派遣"], ["族群上限","144 只，德哈卡另计"]],
        "进攻间隔从 60 秒起，在第 6、9、12、15 分钟依次缩短至 45、30、20、15 秒。德哈卡可以拖拽、治疗和制造分身，族群每 30 秒重新选取目标。",
        "把脆弱的远程单位留在前排身后，防止拖拽。用范围攻击清理分身和跳虫，另留防空部队保矿。第 15 分钟后战斗间隔很短，优先推进任务目标。"),
    boss.OMEN_REBUILD: (
        [["移动方式","空中"], ["生命 / 护盾","12000 / 3600"], ["护甲","3"], ["裂隙生命","550"]],
        "造成伤害时按伤害量的三分之一回盾。交战时每 30 秒可打开 3 道裂隙，裂隙每 4 秒增援一次，持续 24 秒。濒死时会献祭 10 格内符合条件的友军，按其生命与护盾上限之和恢复生命和护盾。",
        "分散躲开闪电与轨道轰炸，派小队摧毁裂隙。击杀前先清空它身边的援军，再集中防空火力收尾，避免它靠献祭续命。"),
}


# Unupgraded chassis from UnitData, HTXLHybridMercUnitData and SlayRoyalUnitsA.
# The contract applies research, rank, traits and area bonuses before the life floor.
# Name, icon, life, shields, armor, combat characteristics.
BOUNTY_UNITS = {
    "AP_HammerSecurity": ("铁锤安保","btn-unit-terran-maraudermercenary",125,0,1,"劫掠者的榴弹擅长打击重甲，震撼弹会拖慢前排。"),
    "AP_DevilDog": ("恶魔犬","btn-unit-terran-firebatmercenary",160,0,1,"强化喷火器覆盖近距离扇面，成群的轻甲步兵尤其危险。"),
    "AP_Hydralisk": ("刺蛇","btn-unit-zerg-hydralisk",80,0,0,"可对空对地。狂暴提高射速，爆裂刺针和麻痹刺针威胁密集阵型。"),
    "AP_SpartanCompany": ("斯巴达连队","btn-unit-terran-goliathmercenary",165,0,1,"多重锁定让机甲可以同时攻击空中与地面目标，生物钢能持续修复受损机体。"),
    "APRogueMercRI13": ("RI-13「不朽」","btn-unit-zerg-roach",150,75,6,"重装机械佣兵，受蟑螂科技强化。带屏障，远程喷酸，近身改用灵能利刃。"),
    "AP_DuskWing": ("黄昏之翼","btn-unit-terran-bansheemercenary",175,0,0,"具备隐形科技的空中对地目标。集束弹头会波及邻近单位，脱战后可自行修复。"),
    "AP_RG_HERCMengsk": ("皇家破坏者","rg-hercmengsk",550,0,3,"满级重装近战步兵。抓钩能迅速接近地面部队，军衔会额外提高生命和回复速度。"),
    "AP_RG_WarhoundMengsk": ("芬里尔连队","rg-warhoundmengsk",250,150,2,"满级皇家机甲有强化护盾，配备近战武器和龙卷导弹，能迅速打散地面阵型。"),
    "AP_ColossusTaldarim": ("天罚行者","btn-unit-protoss-colossus-taldarim",200,150,1,"蓄力光束射程远，单次伤害高。空中追踪让它也能瞄准空军。"),
    "AP_ThorMengsk": ("黑锤","btn-unit-terran-thormengsk",600,0,3,"满级皇家雷神具备护甲光环与防空火力，能切换到驻防模式。"),
    "AP_Ultralisk": ("雷兽","btn-unit-zerg-ultralisk",500,0,3,"掘地冲锋能绕过前排，巨刃横扫近身地面目标，组织同化可在战斗中恢复生命。"),
    "AP_SiegeBreaker": ("突围者","btn-unit-terran-siegetankmercenary-tank",200,0,1,"重型坦克可进入攻城模式，配有强化炮弹和蜘蛛雷科技。"),
    "AP_ImmortalTaldarim": ("先锋","btn-unit-protoss-immortal-taldarim",200,100,1,"融合迫击炮能覆盖大范围地面区域，移动射击使追击它的步兵很容易遭到反击。"),
    "AP_Battlecruiser": ("战列巡航舰","btn-unit-terran-battlecruiser",550,0,3,"空中重舰，同时具备大和炮、导弹舱、防御矩阵和战术跃迁科技。"),
    "AP_CarrierTaldarim": ("天霸","btn-unit-collection-taldarim-carrier",300,150,2,"塔达林航母可用激光攻击，强化护盾和跃迁科技使它能够脱离交火。"),
    "AP_HotSLeviathan": ("利维坦","btn-unit-zerg-leviathan",1000,0,2,"空中巨兽，可以对空对地。生物电浆和生物静滞会威胁集中行动的部队。"),
    "AP_SOAMothershipv4": ("塔达林母舰","btn-unit-protoss-mothership-taldarim",1000,1000,2,"空中旗舰有厚重的护盾，具备黑洞、直线攻击与闪现能力。"),
}


# Same chassis can have multiple contracts. Keep advice specific to each encounter.
BOUNTY_TACTICS = (
    "先点掉陆战队员，再用空军对地。若走地面路线，分散轻甲步兵，别让重甲车队在狭口被减速。",
    "把喷火方向引向单个耐打的前排，远程部队从侧面包抄。空军清掉护卫后可安全追击。",
    "优先击杀随行刺蛇，分散后从两侧同时开火，避免在狂暴期间排成一列撤退。",
    "别用空军吸引火力掩护步兵。集中地面反装甲火力，连续输出压过机体回复。",
    "先消灭能对空的刺蛇护卫。让空军从侧面打击，或用高单发武器等屏障消退后再齐射。",
    "保留一次扫描，侦测单位跟在战机后面。用空对空火力追击，地面步兵不要聚在同一处。",
    "让廉价前排先吃抓钩，主力保持间距。空军绕开敌方防空后可以持续打击这名近战目标。",
    "用小队引出导弹，主力从另一侧破盾。持续施压，防止它在两次交火之间回满护盾。",
    "用便宜的前排接第一发光束，追猎者护卫倒下后立刻包夹。别把所有输出压在一艘重舰上。",
    "利用机甲转场慢的特点，从两侧用远程反甲火力夹击。它半血强化时拉开，别让战机扎堆。",
    "一队前排引出冲锋，另一队侧移后齐射。先清刺蛇，再用空军追击，避免让它靠近密集的步兵。",
    "带侦测排雷。空军先点掉陆战队员，再从高地边缘切入，避开攻城炮覆盖的道路。",
    "先引开光环范围内的护卫，再用地面重炮逼它转移。半血后保留退路，等强化结束再接战。",
    "切断它接触地面目标的机会。清掉两只刺蛇后，让战机持续追击，地面部队分两路撤出冲锋方向。",
    "用空军消灭两名追猎者后直取本体。地面部队在开阔地展开，看到炮弹落点就横移。",
    "从两个方向派出小股部队诱导蓄力，快速单位趁射击间隔缩短距离。半血后让受伤单位先撤。",
    "分开部署战机和地面对空部队，留扫描应对隐形。先用小队逼出防御矩阵，再把爆发火力打在舰体上。",
    "准备多组能独立对空的部队，分担大和炮的威胁。被导弹舱锁定的战机散开，给地面火力留出追击路线。",
    "用快速战机盯紧母舰，留一组预备队应对跃迁。打破护盾后保持接触，趁它尚未恢复集中击杀。",
    "先清刺蛇，再分两翼对空。避免全部火力被同一轮静滞压住，轮换撤出受伤单位。",
    "把防空火力分成三组，从不同方向压近。避开黑洞与直线攻击，破盾后保留机动队追击闪现。",
)


def bounty_rows():
    buffs = ElementTree.parse(ARCH / "SlayBugfixes.xml")
    galaxy = (ARCH / "APRogueRelicExpansion.galaxy").read_text("utf8")
    spawn = galaxy.split("void APRG_BountySpawnBoss(int slot, int player) {",1)[1].split("\n}",1)[0]
    floors = re.findall(r"scale = (\d+)\.0;", spawn)
    assert len(floors) == 5 and len(BOUNTY_TACTICS) == len(bounty.BOSS_TABLE)
    for i, (tier, unit, name, en) in enumerate(bounty.BOSS_TABLE):
        assert f'if (idx == {i}) {{ return "{unit}"; }}' in galaxy
        chassis, icon, hp, shields, armor, ability = BOUNTY_UNITS[unit]
        guard = "刺蛇" if i in (2,4,10,13,19) else "追猎者" if i in (8,14,15,18,20) else "陆战队员"
        count = (tier+1)//2
        buff = buffs.find(f"CBehaviorBuff[@id='APRogueBountyBossT{tier}']/Modification")
        bonus = float(buff.find("VitalMaxFractionArray[@index='Life']").attrib["value"])
        damage = float(buff.find("DamageDealtFraction[@index='Ranged']").attrib["value"])
        armor_bonus = buff.find("LifeArmorBonus").attrib["value"]
        facts = [["基础单位",chassis], ["基础生命 / 护盾 / 护甲",f"{hp} / {shields} / {armor}"],
                 ["悬赏加成",f"生命与护盾 +{bonus:.0%}，双甲 +{armor_bonus}，伤害 +{damage:.0%}"],
                 ["出场生命下限",floors[tier-1]], ["护卫",f"{guard} × {count}"], ["侦测范围",buff.attrib["Detect"]+" 格"]]
        traits = f"携带 {count} 项特性，可能获得攻速或移速 +15%、双甲 +2、每秒恢复 3 点生命。第二幕起每幕再提高 10% 生命与护盾，最多 3 层。"
        if tier >= 3:
            traits += "首次降到半血及以下时，攻速提高 20%，双甲再加 2，持续 8 秒。"
        contract = (f"接取后，下一战从第 8 秒起留意地图标记。击杀目标完成委托。奖励以悬赏栏为准，"
                    f"军费类奖励为 {bounty.CREDIT_REWARDS[tier]} 军费，基础失败罚金 {bounty.PENALTIES[tier]}，取消费 {bounty.CANCEL_FEES[tier]}。")
        row = add("bosses",f"bounty_{i:02d}",name,ability,f"悬赏目标 · {tier} 星","icons/"+icon+".png",
                  alias=en,facts=facts,details=[["弱点与对策",BOUNTY_TACTICS[i]],["强化机制",traits],["悬赏委托",contract]])
        relate(row,"接取委托","commanders:raynor","悬赏目标")


def encounters():
    types = dict(negative="风险事件", exchange="交换事件", positive="机遇事件")
    nouns = dict(upgrade="科技", potion="支援品", relic="遗物", unit="单位")
    for key, event in events.EVENTS.items():
        choices = []
        for o in event["options"]:
            option = dict({"gain":0,"cost":0}, **copy.deepcopy(o))
            scale_credits({"options":[option]})
            phrases = []
            if o.get("reward") in nouns:
                kind = o["reward"]
                count = o.get("potion_count",1) if kind=="potion" else 1
                phrases.append(f'随机获得 {count} 件{nouns[kind]}')
            if o.get("requires_units"):
                phrases.append("需要已解锁"+"、".join(map(label,o["requires_units"])))
            fixed = o.get("units",[])+o.get("fixed_techs",[])
            if fixed:
                phrases.append("获得"+"、".join(map(label,fixed)))
            if o.get("random_tech_count"):
                phrases.append(f'额外获得 {o["random_tech_count"]} 项相关科技')
            for extra in o.get("extra_rewards",[]):
                if extra["kind"]=="credits":
                    phrases.append(f'额外获得 {extra["min"]*CREDIT_MULTIPLIER}～{extra["max"]*CREDIT_MULTIPLIER} 军费')
                else:
                    phrases.append("额外获得随机"+nouns[extra["kind"]])
            if o.get("event_relic_pool"):
                phrases.append("随机获得一件事件遗物")
            if m := o.get("extra_mutations"):
                phrases.append(f'额外承受 {m["count"]} 个因子，持续 {m.get("duration",1)} 场战斗')
            effect = clean(events.effect(option))
            if not phrases or effect not in ("此选项无额外消耗或奖励","拒绝交换不收取军费。"):
                phrases.insert(0,effect)
            choices.append([o["title_zh"]," · ".join(phrases)])
        row = add("events", key, event["zh"], event["description"][1], types[event["type"]],
                  event.get("scene_art"),alias=event["title"], details=choices)
        if event.get("acts"):
            row["facts"] = [["出现区域","、".join(ACTS[i-1] for i in event["acts"])]]
        for option in event["options"]:
            for rid in [option.get("event_relic"), *option.get("event_relic_pool",[])]:
                if rid:
                    relate(row,"关联遗物","relics:"+rid,"事件来源")


def commanders():
    from slay_overmind import EVOLUTION
    guides = {
      "raynor": "开局解锁星轨指挥部、析象扫描和战地豪猪的佣兵权限。在悬赏栏接取委托，完成后提高委托人的好感度。在游骑兵酒馆查看支援、专属科技和盟友承诺。承诺提供持续效果，还能从指挥中心呼叫援军。",
      "abathur": "先选择躯体原型，再按节点数和生物质容量组合组件。注意组件的组合能力，催化剂可以同时强化多个方案。",
      "kerrigan": "开局获得反隐科技「灵能感知」。在利维坦中处置星球、分配异变点数并任命虫母。霸权越高，帝国的追击越频繁。点数商店与异变天赋共享部分技能，天赋树负责的技能不会重复出售。",
      "artanis": "在军备库查看星灵单位的派系归属。结合初始遗物的派系效果安排招募，用亚顿之矛支援前线。",
      "stukov": "在斯托科夫之心选择感染宿主和嫁接路线。机械部队可以积累生物质，限时步兵负责补充前线。英雄的技能与单位改造分开管理。",
      "mengsk": "通过帝国财政与政策调整发展方向。先解锁基础部队，再检查对应皇家卫队的购买条件。天命玉玺的开局军费已计入选角页预览。",
      "dehaka": "在原始进化腔选择宿主。先确认槽位与容量，再装配器官、编排基因。装配会影响生产费用，隐性基因需通过原始决斗激活。"
    }
    for cid, c in cmd.COMMANDERS.items():
        facts = []
        if cid in cmd.RECRUIT_INTERVAL:
            facts.append(["招募间隔",str(cmd.RECRUIT_INTERVAL[cid])+" 场战斗"])
        row = add("commanders",cid,c["zh"],guides[cid],RACES[c["race"]],"commanders/"+cid+"_icon.png",
                  alias=c["name"],facts=facts)
        if cid == "raynor":
            relate(row,"初始科技","tech:Scanner Sweep (Command Center)","初始指挥官")
            relate(row,"初始佣兵权限","units:War Pigs","初始指挥官")
        elif cid == "kerrigan":
            relate(row,"初始科技","tech:"+zerg.PERCEPTION,"初始指挥官")
        for n in (*cmd.starting_units(c), *cmd.starting_defenses(c)):
            relate(row, "初始解锁","units:"+n,"初始指挥官")
        for n in ROSTERS[cid]:
            if "units:"+n not in row.get("links",{}).get("初始解锁",[]):
                relate(row,"可招募单位" if cid!="dehaka" else "原始族群","units:"+n,"招募来源")
        for n in sorted(FACILITIES[cid]):
            relate(row,"设施科技","tech:"+n,"关联设施")
    return EVOLUTION


def command_links(evolutions):
    for cid,c in cmd.COMMANDERS.items():
        row = ROWS["commanders:"+cid]
        rid = "relics:"+c["relic"]
        relic = ROWS[rid]
        relate(row,"初始遗物",rid,"所属指挥官")
        row["details"] = [[relic["name"],relic["description"]]]
        if cid in evolutions:
            row["details"].append(["超级进化序列",evolutions[cid]])
            relic["details"] = [["超级进化序列",evolutions[cid]]]
            relate(relic,"进化条件","relics:overmind_sequence","进化对象")
    relate(ROWS["relics:commander_hyperion"],"发放支援","supports:combat_5","获得方式")


CONTACT_ART = ROOT/"apps/web/public/commander-stage/v1/contacts"


def contacts():
    for i, name in enumerate(bar.CONTACTS):
        pledge,_,text,_ = bar.PLEDGES[i]
        odin = i==11
        escorts=[]
        for pair in bar.ESCORTS[i].split():
            unit,num=pair.split(":")
            zh={"Dragoon":"艾尔龙骑士","ZealotAiur":"艾尔狂热者","Odin":"奥丁"}.get(unit) or bar.NAMES[unit]
            escorts.append(f"{zh} ×{num}")
        details=[["呼叫增援","、".join(escorts)+"。首次可立即呼叫，各基地共享冷却。"+
                  ("冷却 240 秒。在场上限为 1，满好感度提高至 2。" if odin else "冷却 120 秒。满好感度后数量翻倍，冷却变为 180 秒。")]]
        for j,need in enumerate(bar.TECH_THRESHOLDS):
            details.append([f"好感度 {need}",bar.CONTACT_TECH[i][j][0]])
        row=add("contacts",bar.PORTRAITS[i],name,text,"初始开放" if i<6 else "边缘星区开放",
                CONTACT_ART/(bar.PORTRAITS[i]+".webp"),
                facts=[["阵营",bar.FACTIONS[i]],["盟友承诺",pledge+" · 35 好感度"]],details=details)
        relate(row,"所属指挥官","commanders:raynor","游骑兵人脉")
        for j,n in enumerate(bar.CONTACT_ITEMS[i]):
            relate(row,"赠送科技","tech:"+n,"人脉来源")
        for code,(contact,q,*_) in sorted(bar.DROPS.items()):
            if contact!=i:
                continue
            key = "supports:tactical_"+str(code)
            support=ROWS[key]
            support["facts"]=[["所需好感度",str(bar.QUALITY_NEED[q])],["酒馆基础军费",str((0,70,140,230,350)[q])]]
            relate(row,"酒馆支援",key,"人脉")


def leviathan():
    import slay_kerrigan as kh
    from slay_hero_training import NATIVE, EXTRA_COSTS
    perception = ROWS["tech:"+zerg.PERCEPTION]
    perception.setdefault("facts", []).append(["限定指挥官", "凯瑞甘"])
    relate(perception, "所属指挥官", "commanders:kerrigan", "专属科技")
    # The primal Impaler and the regular Impaler have the same localized name.
    units = {row["name"]:row for row in section_rows("units")
             if row.get("race")=="异虫" and not row["id"].startswith("units:dehaka_unit::")}
    for i,(title,text,enhance,ultimate,pic) in enumerate(swarm.QUEENS):
        doctrine = army.COUNCIL[i]
        assert doctrine[0] == title
        row=add("swarm",f"queen{i+1}",title,text,"虫母议会",swarm.icon(pic), grade=swarm.QUEEN_QUALITY[i],
            facts=[["解锁","进化序列或点数商店" if i else "初始解锁"],["首次支援",swarm.FIRST_SUPPORT[i]]],
            details=[["强化",enhance],["终极",ultimate],[doctrine[4],doctrine[5]]])
        if i:
            row["facts"].append(["点数商店",str(EXTRA_COSTS["queen"][swarm.QUEEN_QUALITY[i]-1])+" 点"])
            row["prices"]=[kh.queen_price(SimpleNamespace(slay_config={"difficulty_preset":p}),i+1) for p in (0,4)]
    for key, name, first, desc, second, enhanced, third, ultimate, *cast in army.SPECIALTIES:
        unit = units[name]
        queen = ROWS["swarm:queen"+key]
        row = add("swarm", "strain"+key+"-"+unit["id"].split(":",1)[1],
                  name+" · "+queen["name"], desc, "兵种进化",
                  facts=[["任命",first]], details=[["强化 · "+second, enhanced],["终极 · "+third, ultimate]])
        row["icon"] = unit["icon"]
        if cast:
            row["details"].append([cast[0]+"施放",cast[1]])
        relate(row,"任命虫母",queen["id"],"兵种进化")
        relate(row,"适用兵种",unit["id"],"虫母强化")
    for i,(unit,team) in enumerate(zip(cmd.BROOD_WAR_MERCS,army.COMPANIES,strict=True)):
        details = []
        for k,(name,desc) in enumerate(team["tech"]):
            tier = army.tier(k)
            rank = quality.QUALITIES[tier][1] if tier else "签约"
            details.append([f"{rank} · {name}", desc])
        row = add("swarm",f"company{i+1}",team["name"]+" · 佣兵研究",
                  "签约后获得前两项能力。每档研究一项即可开放下一档，两条路线可以混合研究。传说形态同时只能启用一种，解锁后可在战前免费切换。",
                  "佣兵研究","icons/"+team["icon"],facts=[["研究路线"," / ".join(team["paths"])],
                  ["参战抵扣","前 5 场参战胜利各获得本队 1 项普通科技价格的抵扣额度。"]],details=details)
        relate(row,"签约单位","units:"+unit,"佣兵研究")
    for i,(title,cap,text,pic,skill) in enumerate(swarm.TALENTS):
        branch=("刀锋之躯","灵能风暴","虫群意志","吞噬进化")[i//12]
        row=add("swarm",f"talent{i+1}",title,text,branch,swarm.icon(pic),
                facts=[["分支投入",f"{kh.requirements(i)} 点"],["等级上限",str(cap)]])
        if skill:
            n=NATIVE["kerrigan"][skill]
            row["facts"].append(["关联技能",label(n).split("（")[0]])
            relate(row,"基础技能","tech:"+n,"利维坦天赋")
    for i,(name,desc,pic) in enumerate(swarm.FORMS):
        add("swarm",f"form{i+1}",name,desc,"终极进化",swarm.icon(pic))
    for i,(title,desc) in enumerate(swarm.GENES):
        add("swarm",f"gene{i+1}",title,desc,"星球基因")
    for i,(title,*_) in enumerate(swarm.WORLDS):
        options=kh._options({},{"world":i+1},(),False)
        add("swarm",f"world{i+1}",title,"首次处置的基础收益。实际霸权和奖励会随征服进度、持有遗物变化。","星球处置",
            details=[[entry["name"],entry["desc"]] for entry in options])
    add("swarm","dominion","霸权与征服","五种处置方式都可达到满霸权。","星球处置",
        details=[["战斗胜利","普通战斗 +1，高危 +2，首领 +3，虚空终章 +6。完成全部支线或全部挑战另加1，凯瑞甘阵亡扣1。"],
                 ["处置星球","占领、毁灭 +3。感染、吞噬、放过 +2。放过降低下一战的追击强度，不扣霸权。"],
                 ["成型进度","帝国领域超过30、边缘星区超过60后新增霸权减半，余下半点会保留。处置5、12、18、23颗星球时，霸权至少为20、50、75、100。每溢出20点获得1点异变。"],
                 ["占领","军费收入有期限，行星特性永久保留。每占领3颗抽取一次科技。"],
                 ["吞噬","第一次及之后每隔一次吞噬可以选择基因。已集齐全部基因时改为获得1点异变。"]])
    add("swarm","legion","感染军团","每次感染随机加入一支5人口小队，军团最多100人口。按编制顺序循环部署至战斗结束，由电脑控制，不占用玩家人口。","星球处置",
        details=[["部署","第90秒开始，每60秒循环出击，每队最多存活90秒。仅有1至2队时每90秒全员出击。满20队后首批和间隔均缩短至45秒。"],
                 ["军团扩编","初始每批最多2队，编制每增加25人口自动多派1队，满编每批6队（30人口）。同一队不会重复在场。3队时轮流派出2队、1队，5队时轮流派出3队、2队。"],
                 ["强化","25人口生命提高10%，50人口攻速提高10%，75人口登场前10秒减伤20%。满编后可以替换一支或保留原编制，两者都获得75军费。"],
                 *[[name,desc] for name,desc,_ in swarm.SQUADS]])
    for value,name,text in swarm.THREATS:
        add("swarm",f"threat{value}",name,text,"帝国追击",facts=[["霸权阈值",str(value)]])
    for row in section_rows("swarm"):
        relate(row,"所属指挥官","commanders:kerrigan",row["group"])


def hero_skills():
    import slay_hero_training as hero
    from slay_stukov_hero import specs
    def skill_group(h, i):
        tag = {"manual":"手动","auto":"自动施法","passive":"被动"}[hero.page(h,i)]
        return COMMANDERS[h]+" · "+tag
    for h,entries in hero.skills().items():
        for i,skill in enumerate(entries,13):
            facts=[["解锁等级",str(skill["level"])],["所需点数",str(skill["price"])]]
            if h=="stukov" and i==30:
                facts.append(["条件","病毒飞升"])
            if skill["energy"]:
                facts.append(["能量",str(skill["energy"])])
            if skill["cooldown"]:
                facts.append(["冷却",str(skill["cooldown"])+" 秒"])
            row = add("skills",h+str(i),skill["name"],skill["desc"],skill_group(h,i),
                      "icons/"+skill["icon"]+".png",facts=facts)
            relate(row,"所属指挥官","commanders:"+h,"点数商店技能")
        for i,cost in hero.PRICES[h].items():
            key = hero.NATIVE[h][i]
            if h=="kerrigan" and key in hero.tree_skills():
                continue
            row=ROWS["tech:"+key]
            row["trainingGroup"]=skill_group(h,i)
            level=specs()[key].get("required_level",0) if h==hero.S else 1
            row.setdefault("facts",[]).extend([["点数商店",str(cost)+" 点"],["解锁等级",str(level) if level else "不限"]])
            relate(row,"所属指挥官","commanders:"+h,"点数商店技能")


def guides():
    def topic(k,title,text,group,details=(),links=()):
        row=add("mechanics",k,title,text,group,details=details)
        for dest in links:
            relate(row,"继续阅读",dest,"相关指南")
    topic("start","第一次出发","选定指挥官和难度后，在星图选择可达的节点。出发前先看战前简报里的主目标、奖励目标与因子。","旅程",
          [["选路线","先看下一层能到达的节点。高危战斗有更强的敌人，缺少关键科技时可以先走补给路线。"],
           ["整备","在军备库核对已解锁单位与配套科技，检查支援栏里的六个位置。商店军费和战斗内的晶体矿分开计算。"],
           ["打完一关","完成主目标才能获胜。部分奖励由检查点发放，还有一些在胜利后选择。回到星图前先处理待领取的奖励。"]])
    topic("difficulty","难度与科技价格","表中为五档预设的基础军费和每关科技抽取上限。科技价格按普通、精良、稀有、史诗、传说排列。","旅程",
          [[p["name"],f'初始 {p["starting_credits"]} 军费，每关最多抽取 {p["tech_draw_limit"]} 次。科技价格为 '+
            " / ".join(str(p["tech_price_"+str(j)]) for j in range(1,6))+" 军费。"] for p in PRESETS]+
          [["自定义难度","价格和每关抽取上限可以单独调整。指挥官遗物、专属设施和旅程中的加成另计。"]])
    topic("nightmare","七咒之梦魇","在指挥官选择页开启，难度锁定为残酷，同时获得掠夺、坚韧和时运。标准模式不提供这个选项。","旅程",
          [["支援栏","最多保留 6 件支援品，溢出的支援品作废。"],["胜利军费","结算倍率锁定为 80%。"],
           ["敌方强化","帝国领域的敌军攻击、护甲、生命和护盾提高 10%。边缘星区获得 3 攻 3 防，星灵领域起获得 5 攻 5 防。从边缘星区开始，敌军护甲、生命和护盾提高 20%。"],
           ["我方承伤","从边缘星区起，己方受到的伤害提高 20%。"],["科技抽取","固定二选一，增加候选数量的科技不会出现。"],
           ["首领因子","从边缘星区起，高危关卡有 30% 概率附带首领因子。首领关有 2 个，虚空终章有 3 个。"],
           ["虚空诅咒","边缘星区的高危关卡和首领关提前使用星灵领域的强度。"],
           *[[title,desc] for title,desc,_ in SEVEN_BOONS.values()],
           ["专属奖励","在遗物或支援品栏目筛选「七咒专属」，可查看 66 件遗物与 17 件战斗支援品。这些物品只在七咒之梦魇中出现。"]],["mechanics:difficulty"])
    for key in SEVEN_BOONS:
        relate(ROWS["mechanics:nightmare"],"开局祝福","blessings:nightmare_"+key,"相关指南")
    for entry in (*section_rows("relics"),*section_rows("supports")):
        if entry["group"]==SEVEN_GROUP:
            relate(entry,"相关指南","mechanics:nightmare")
            if "守护之壳" in entry["description"]:
                relate(entry,"关联祝福","blessings:nightmare_tenacity","联动"+SECTIONS[entry["section"]])
    topic("store","商店与检查点","普通商店刷新和检查点重抽消耗不同的资源。刷新货架前先看清剩余军费。","经济",
          [["商店刷新","每层的基础费用依次为 250、400、600 军费，后续保持 600。进入下一层重新计价。遗物和政策可能改变费用。"],
           ["检查点重抽","重抽会替换本次的候选奖励。每关科技抽取上限限制的是获得抽取的次数，和每次能从几项中选择是两条规则。"],
           ["科技归属","单位详情列出科技表明确关联的兵种。通用加成、变形继承与指挥官专属规则可能对更多单位生效。"]],["mechanics:difficulty"])
    topic("evolution","蜕变遗物","先取得基础遗物，再从获得时开始累计条件。点击下方的基础遗物可以继续查看蜕变效果。","经济",
          links=["relics:"+n for n in EVOLUTIONS])
    topic("contracts","悬赏与盟友承诺","完成悬赏时，每颗星提供 2 点基础好感度。也可以花军费每次增加 1 点，最高 50 点。","指挥官",
          [["解锁人脉","首批 6 位人脉从开局可用，边缘星区起开放其余 7 位。"],
           ["赠送科技","达到 15、35 好感度时分别获得指定科技。已有科技折算为基础价格的 80% 军费。"],
           ["盟友承诺","35 好感度起可启用。通常只能选一份，指挥官遗物进化后可以选两份。两位盟友的增援各自计算冷却。"]],
          ["commanders:raynor","contacts:tychus","relics:commander_hyperion"])
    topic("brood","幼虫与高级变异","雷兽位于幼虫的主指令面板，巢虫领主等进阶兵种位于「高级变异」。兵种解锁和局内科技建筑是两项独立条件。","指挥官",
          [["雷兽","检查军备库的雷兽解锁记录和局内的雷兽窟。使用普通幼虫的主面板查看训练按钮。"],
           ["高级变异","检查所需的潜伏者巢穴或巨型尖塔。直接孵化会一次性收取两段变异的费用。"]],
          ["units:Ultralisk","units:Brood Lord","units:Lurker","units:Guardian","commanders:kerrigan"])
    topic("council","虫母议会与天赋","初始解锁扎加拉，其他虫母可通过进化序列或英雄点数商店取得。解锁后还需要任命才能获得支援。","指挥官",
          [["点数商店","每层最多出售 4 项技能。虫母与异虫支援品共用另外 4 个栏位，两类商品没有固定配额。"],
           ["常规部队","任命虫母后，常规部队生命提高 25%、武器伤害提高 20%、护甲增加 1 点。霸权达到 50 时提高至 35%、30%、1 点，达到 75 时提高至 45%、40%、2 点。多位虫母共享这项加成。"],
           ["兵种进化","每位在任虫母另有兵种专长。霸权达到 50 或掌握万虫之母后获得强化。霸权达到 75 后可花费 2 点异变点数进化，解锁终极能力。"],
           ["佣兵研究","在进化序列签约后，进入利维坦的佣兵研究页。每支佣兵拥有独立的研究路线和参战抵扣额度。"],
           ["异变天赋","每条分支按已投入点数解锁后续层级。与点数商店重复的技能由天赋树负责。"],
           ["星球处置","选择前比较持续收益、立即奖励和霸权变化。霸权跨过阈值后，帝国追击的频率和兵种会改变。"]],
          ["commanders:kerrigan","tech:"+zerg.PERCEPTION,"swarm:queen1","swarm:queen3","swarm:queen7",
           *["swarm:company"+str(i+1) for i in range(len(army.COMPANIES))]])
    topic("primal","器官装配与基因","先选宿主。悬停器官可以查看其适用槽位，拖至对应槽位即可装配。拖回背包或右键卸下，每次改动都会保存。","指挥官",
          [["装配成本","检查个体容量、全军容量和生产加价。背包可以按类别多选筛选，也可以切换为卡牌视图。"],
           ["基因表达","在基因编排页比较显性与隐性效果。原始决斗可能激活隐性基因。"]],["commanders:dehaka"])


def emit(check):
    item_rows()
    evos = commanders()
    gear_rows()
    command_links(evos)
    factors()
    bounty_rows()
    encounters()
    contacts()
    leviathan()
    hero_skills()
    guides()
    for cid,c in cmd.COMMANDERS.items():
        if any("units:"+n not in ROWS for n in ROSTERS[cid]):
            raise ValueError("Incomplete roster "+cid)
    art = {"cover": image("commanders/background_nebula.png"), "planet":image("home-frontier-planet-v1.png")}
    if EXCLUDED or MISSING:
        raise ValueError(f"Missing descriptions {EXCLUDED}, images {MISSING}")
    for r in ROWS.values():
        fields = (r["name"],r["description"],*sum(r.get("details",[]),[]))
        if not all(fields) or any(re.search(r"::|(?:Upgrade|Button)/Name/|AP_BM_|未编目的藏品",v) for v in fields):
            raise ValueError(r["id"]+" "+repr(fields)[:180])
        for items in r.get("links",{}).values():
            if not all(n in ROWS for n in items):
                raise ValueError(r["id"]+": dangling link")
    for src,dest in EVOLUTIONS.items():
        assert ROWS["relics:"+src]["links"]["蜕变结果"] == ["relics:"+dest]
    exclusive = {"relics:"+key for key,_ in seven.entries()}
    exclusive.update("supports:tactical_"+str(k) for k in supplies.IDS)
    exclusive.update("blessings:nightmare_"+key for key in SEVEN_BOONS)
    assert {r["id"] for r in ROWS.values() if r["group"]==SEVEN_GROUP} == exclusive
    assert all(ROWS[k].get("icon") in ICONS for k in exclusive)
    assert "commanders:kerrigan" in ROWS["tech:"+zerg.PERCEPTION]["links"]["所属指挥官"]
    assert len([r for r in section_rows("swarm") if r["group"]=="兵种进化"]) == len(army.SPECIALTIES)
    assert all(len(ROWS[f"swarm:company{i+1}"]["details"])==len(team["tech"])
               for i,team in enumerate(army.COMPANIES))
    assert all("tech:"+n in ROWS["units:Colossus"]["links"]["关联科技"] for n in s.COLOSSUS_TECH)
    assert len(section_rows("bosses")) == len(boss.FACTORS) + len(bounty.BOSS_TABLE)
    assert set(UNIT_GUIDES) == set(boss.UNIT_FACTORS)
    assert not any("units:"+a in ROWS for a in ALIASES)
    assert all("tech:"+n in ROWS for n in s.MERCENARY_CUSTOM_UPGRADE_ITEMS)
    for i,preset in enumerate(PRESETS):
        assert tuple(preset[key] for key in balance.TECH_PRICE_KEYS)==balance.tech_prices(
            SimpleNamespace(slay_config={"difficulty_preset":i}))
    content = dict(version=VERSION,sections=SECTIONS,grades=[v[1] for v in quality.QUALITIES.values()],
                   **art,rows=list(ROWS.values()))
    data = json.dumps(content, ensure_ascii=False, separators=(",",":"))
    files = {"data/wiki-bundle.js": "window.__WIKI_DATA__="+data+";\n",
             "data/wiki-data.json":data+"\n"}
    files["data/item-quality.json"]=json.dumps({r["id"]:r["quality"] for r in ROWS.values()
                                                if "quality" in r},ensure_ascii=False)+"\n"
    for section in SECTIONS:
        buf = io.StringIO()
        writer = csv.writer(buf,lineterminator="\n")
        writer.writerow(["名称","分类","种族","品质","说明","数值","详情","关联","外文名"])
        for r in section_rows(section):
            facts = list(r.get("facts",[]))
            if "prices" in r:
                facts += [["基础军费",str(r["prices"][0])],["残酷军费",str(r["prices"][1])]]
            def lines(pairs):
                return "\n".join(f"{key}　{value}" for key,value in pairs)
            writer.writerow([r["name"],r["group"],r.get("race",""),r.get("quality",""),r["description"],
                             lines(facts),lines(r.get("details",[])),
                             lines((key,"、".join(ROWS[x]["name"] for x in links))
                                   for key,links in r.get("links",{}).items()),r.get("alias","")])
        name = "consumables" if section=="supports" else section
        files["data/"+name+".csv"] = "\ufeff"+buf.getvalue()
    report = dict(version=VERSION,total=len(ROWS),counts={k:len(section_rows(k)) for k in SECTIONS},
                  images=len(ICONS),sha256=hashlib.sha256(data.encode()).hexdigest())
    files["data/build-report.json"] = json.dumps(report,indent=2,ensure_ascii=False)+"\n"
    changed=[]
    for file in [*files,*ICONS]:
        path=WIKI/file
        blob=files[file].encode() if file in files else ICONS[file].read_bytes()
        if path.is_file() and path.read_bytes()==blob:
            continue
        changed.append(file)
        if not check:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(blob)
    print(json.dumps(report,ensure_ascii=False))
    if check and changed:
        raise SystemExit("Wiki 数据未同步 " + str(changed[:12]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on out-of-date data without writing.")
    emit(parser.parse_args().check)
