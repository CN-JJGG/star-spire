"""Contact research is projected into the armory, never charged as a purchase."""
from unittest.mock import patch
from test_victory_reward_optional import JourneyCase
from inventory import Inventory, item_visuals
from slay_features import related_tech
from slay_local_item_ids import RESEARCH_NAMES
from slay_performance import invalidate
from slay_raynor_bounty import state
from slay_zhcn import tr
import slay_raynor_bar as bar
import slay_relic_expansion as relic


class RaynorArmoryTest(JourneyCase):
    def journey(self):
        s,c,_ = self.open_journey([1], [])
        self.enterContext(patch.object(s,"_state_file",return_value=self.run/"slay_state.json"))
        c.slay_config.update(commander_mode=True,commander_id="raynor",races=["terran"])
        c.slay_config["nodes"]["1"]["act"] = 2
        return s,c,state(s,c),s.state(c).setdefault("purchases", {})

    async def test_all_contacts_visible_in_unit_rows_and_technology(self):
        s,c,d,items = self.journey()
        d["trust"] = {str(i):35 for i in range(13)}
        units = ["Viking","Siege Tank","Science Vessel","Marine","Spectre","Medic","Marauder","Vulture",
                 "Dark Templar","Dragoon","Zealot","Hydralisk","Roach","Thor","Infested Diamondback"]
        items.update(dict.fromkeys(units,1))
        before = dict(items)
        rows = Inventory(s,c).snapshot()["rows"]
        techs = [r for r in rows if r["category"]=="科技" and r["group"]=="游骑兵酒馆"]
        self.assertEqual(len(techs),26)
        self.assertEqual(bar.armory_grants(s,c),set(sum(bar.CONTACT_ITEMS,())))
        by_unit = {r["name"]:{t["name"]:t for t in r["related"]} for r in rows if r["category"]=="单位"}
        for i,pair in enumerate(bar.CONTACT_ITEMS):
            for name in pair:
                with self.subTest(item=name):
                    title = tr(s.shop_entry_display_name(name))
                    parent, = set(s._unit_specific_parent_names(name)) & set(units)
                    tech = by_unit[tr(s.shop_entry_display_name(parent))][title]
                    self.assertTrue(tech["owned"])
                    self.assertEqual(tech["count"],1)
                    self.assertIn(bar.CONTACTS[i],tech["description"])
                    row, = [r for r in techs if r["description"].startswith(title+"\n")]
                    self.assertEqual(row["quality"],item_visuals(s,name)["quality"])
                    self.assertEqual(row["icon"],tech["icon"])
        self.assertEqual(items,before)
        self.assertNotIn("contact_tech_settled",d)

    async def test_legacy_trust_and_mercenary_parent(self):
        s,c,d,items = self.journey()
        d.pop("trust_cap")
        d["trust"] = {"0":4,"3":12,"9":12}
        items.update({"Hel's Angels":1,"War Pigs":1,"Dragoon":1})
        inv = Inventory(s,c)
        def unlocked():
            return {r["name"]: [t for t in r["related"] if "来源 · " in t["description"]]
                    for r in inv.snapshot()["rows"] if r["category"]=="单位"}
        c.slay_config["nodes"]["1"]["act"]=1
        self.assertEqual({k:len(v) for k,v in unlocked().items()},{"地狱天使":1,"战地豪猪":2,"龙骑士":0})
        self.assertEqual(d["trust_cap"],50)
        c.slay_config["nodes"]["1"]["act"]=2
        self.assertEqual(len(unlocked()["龙骑士"]),1)
        c.slay_config["commander_id"]="mengsk"
        self.assertFalse(any(unlocked().values()))

    async def test_compensated_and_stacked_tech_not_counted_twice(self):
        s,c,d,items = self.journey()
        key = bar.CONTACT_ITEMS[0][0]
        items.update({key:2,"Viking":1})
        rooms = s.state(c)["rooms"]
        self.assertGreater(bar._raise_trust(s,c,d,"0",15,rooms),0)
        money = rooms["credit_bonus"]
        for _ in range(2):
            rows = Inventory(s,c).snapshot()["rows"]
            sourced = [r for r in rows if "来源 · "+bar.CONTACTS[0] in r["description"]]
            self.assertEqual([r["count"] for r in sourced],[2])
            related = [t for r in rows for t in r["related"] if "来源 · " in t["description"]]
            self.assertEqual([t["count"] for t in related],[2])
        self.assertEqual(items[key],2)
        self.assertEqual(rooms["credit_bonus"],money)

    async def test_contract_overlap_and_mission_unlocks(self):
        s,c,d,_ = self.journey()
        d.update(tech=["ally"+str(i) for i in range(7)],trust={str(i):35 for i in range(13)})
        shown = bar.armory_technologies(s,c)
        self.assertEqual(len(shown),30)
        self.assertEqual(sum(" · " in r["source"] for r in shown),3)
        self.assertEqual({r["item"] for r in shown},bar.armory_grants(s,c,1))
        for mid,total in [(1,30),(2,12)]:
            research,grants=map(int,bar.commands(s,c,d,mid)[0].split()[-2:])
            self.assertEqual(research.bit_count()+grants.bit_count(),total)
            self.assertEqual(len(bar.armory_grants(s,c,mid)),total)

    async def test_anvil_follows_the_armory(self):
        s,c,d,items = self.journey()
        items["Marine"]=1
        items.update({name:1 for name,_ in related_tech(c,"Marine")
                      if name not in RESEARCH_NAMES and name not in bar.CONTACT_ITEMS[3]})
        invalidate(c)
        d["trust"]={"3":34}
        self.assertNotIn("Marine",relic.full_tech_units(s,c))
        state(s,c)["trust"]["3"]=35
        self.assertIn("Marine",relic.full_tech_units(s,c))
