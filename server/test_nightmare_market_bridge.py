"""Exercise the launcher market, acquisition ledger and native command bridge together."""
from collections import Counter
from unittest import TestCase

import test_relic_shop50 as fixture
from slay_adventure_gear import add_gear, available_catalog, catalog_entry, gear, stock
from slay_adventure_shop import economy
from slay_battle_potions import native_slots
from slay_expedition import checkpoint_payout, grant, records
from slay_night_supplies import IDS
from slay_relic_expansion import native_commands
from slay_relic_rewards import pool
from slay_relic_shop50 import _spend
from slay_seven import entries, roster
from slay_seven_pickup import acquired, candidates


def start(*items, commander="raynor", nightmare=True):
    s,c,shop = fixture.RelicShopTest().start(*items,commander=commander,nightmare=nightmare)
    c.mission_id_to_location_ids = {1:[]}
    c.locations_for_mission_id = lambda *args: []
    return s,c,shop


class NightmareBridge(TestCase):
    def test_market_and_discounts_by_commander(self):
        for cid in ("raynor","dehaka","abathur","mengsk","kerrigan","stukov","artanis"):
            with self.subTest(commander=cid):
                s,c,shop = start("discount_coupon","counterfeit_coin",commander=cid)
                first = shop.snapshot()
                self.assertTrue(shop.refresh(first["refreshToken"])[0])
                frame = shop.snapshot()
                counts = Counter(r["category"] for r in frame["rows"])
                self.assertEqual((counts["relic"],counts["consumable"]),(4,6))
                self.assertEqual(sum(counts[x] for x in ("technology","component","catalyst","gene","organ")),10)
                eco = economy(s,c)
                items = {r["itemId"]:r for r in frame["rows"] if r["eligible"]}
                self.assertIn(eco["coin_top"],items)
                self.assertEqual(len(eco["coupon_items"]),2)
                for name in eco["coupon_items"]:
                    self.assertEqual(items[name]["price"],s.price_for_item(name,c))
                    self.assertIn("折扣券",items[name]["description"])
                row = items[eco["coupon_items"][0]]
                self.assertTrue(shop.buy(row["token"])[0])
                self.assertEqual(frame["credits"] - s.credits(c),row["price"])

    def test_normal_and_nightmare_pool_isolation_and_protocol(self):
        keys=set(dict(entries()))
        self.assertEqual(len(keys),66)
        self.assertEqual(len(IDS),17)
        for enabled in (False,True):
            s,c,shop=start(nightmare=enabled)
            self.assertNotIn("nm_65",pool(s,c))
            self.assertFalse(add_gear(s,c,"relic::nm_65",allow_event=True))
            grant(s,c,["Siege Tank"])
            self.assertEqual(set(pool(s,c)) & keys,keys if enabled else set())
            supplies={"tactical_"+str(i) for i in IDS}
            self.assertEqual(set(available_catalog(c,"potion")) & supplies,supplies if enabled else set())
            c.slay_config["developer_mode"]=True
            for name in ["potion::"+key for key in supplies]+["relic::"+key for key in keys]:
                self.assertEqual(bool(s.developer_catalog_can_buy(c,name)),enabled,name)
                if not enabled:
                    self.assertFalse(add_gear(s,c,name,developer_purchase=True))
            self.assertEqual(shop.developer_page("nm_","遗物")["total"],66 if enabled else 0)
            inv=gear(s,c)
            inv["relics"].extend(sorted(keys))
            messages=native_commands(s,c,1)
            if enabled:
                self.assertIn("?NMShell "+"1"*66+" 1 0",messages)
                self.assertTrue(any(m.startswith("?SpireField ") for m in messages))
                self.assertTrue(any(m.startswith("?NMUnits ") for m in messages))
                self.assertTrue(all(len(m)<=200 for m in messages if m.startswith("?NM")))
            else:
                self.assertFalse(any(m.startswith("?NM") for m in messages))
            c.slay_config["developer_mode"]=False
            for key in supplies:
                inv["support"]=[key]
                active=native_slots(s,c)
                self.assertEqual([r["id"] for r in active],["slay_potion::"+key[9:]] if enabled else [])

    def test_pickups_reopen_and_sacrifice(self):
        s,c,shop=start("spire_01","spire_02")
        self.assertNotIn("AP_AerialTracking",roster(s,c))
        grant(s,c,["Siege Tank"])
        self.assertEqual(candidates(s,c),["Siege Tank"])
        self.assertIn("AP_SiegeTank",roster(s,c))
        for key in ("nm_65","nm_54","nm_66"):
            self.assertTrue(add_gear(s,c,"relic::"+key))
            after=list(gear(s,c)["relics"])
            c.slay_state=s._sanitize_state(s.state(c))
            acquired(s,c,key)
            self.assertEqual(gear(s,c)["relics"],after)
        log=records(s,c)["seven_pickups"]
        self.assertEqual(log["nm_65"]["unit"],"Siege Tank")
        self.assertNotIn("AP_SiegeTank",roster(s,c))
        self.assertNotIn("Siege Tank",s._logic_owned_item_counts(c))
        self.assertEqual(log["nm_66"]["removed"],["spire_01","spire_02"])
        for key,tiers in (("nm_54",(3,4)),("nm_66",(2,3))):
            self.assertEqual(len(set(log[key]["grants"])),2)
            for n in log[key]["grants"]:
                self.assertIn(catalog_entry("relic::"+n)["quality"],tiers)
                if key=="nm_66":self.assertTrue(n.startswith("nm_"))
        msg=next(m for m in native_commands(s,c,1) if m.startswith("?NMShell "))
        for i in (54,65,66):
            self.assertEqual(msg.split()[1][i-1],"1")

    def test_stale_sacrifice_offer_and_empty_case(self):
        s,c,_=start()
        stock(s,c)
        gear(s,c)["stock"]["relics"][0]="relic::nm_65"
        self.assertNotIn("relic::nm_65",stock(s,c)["relics"])
        self.assertTrue(add_gear(s,c,"relic::nm_66"))
        key,=records(s,c)["seven_pickups"]["nm_66"]["grants"]
        self.assertTrue(key.startswith("nm_"))
        self.assertEqual(catalog_entry("relic::"+key)["quality"],2)

    def test_clockwork_and_payout(self):
        for nightmare,limit in ((False,1000),(True,800)):
            s,c,_=start("spire_45",nightmare=nightmare)
            _spend(s,c,limit-1)
            self.assertIn("spire_45",gear(s,c)["relics"])
            _spend(s,c,1)
            self.assertIn("spire_45_plus",gear(s,c)["relics"])
            for kind,field in (("credits","amount"),("dehaka_organ","credits")):
                before={"kind":kind,field:75}
                self.assertEqual(checkpoint_payout(c,before)[field],150 if nightmare else 75)
                self.assertEqual(before[field],75)

    def test_roster_excludes_noncombat_data_and_follows_unlocked_units(self):
        for cid in ("raynor","dehaka","abathur","mengsk","kerrigan","stukov","artanis"):
            with self.subTest(commander=cid):
                s,c,_=start(commander=cid)
                links=roster(s,c)
                self.assertTrue(links)
                self.assertTrue(all(n.startswith(("AP_","APRogue")) for n in links))
                self.assertFalse(set(links)&{"AP_AerialTracking","AP_DH_DehakaHatchery","AP_DH_DehakaCoop","AP_DH_DehakaBarracks"})
                self.assertNotIn("nm_65",pool(s,c))

    def test_economy_forms_only_follow_the_owned_roster(self):
        s,c,_=start("nm_37","nm_47","nm_65")
        grant(s,c,["Viking","Widow Mine","Siege Tank"])
        messages=native_commands(s,c,1)
        links=[k for msg in messages if msg.startswith("?NMUnits ") for k in msg.split()[1:]]
        aliases={}
        for msg in messages:
            if not msg.startswith("?NMForms "):continue
            self.assertLessEqual(len(msg),200)
            words=msg.split()[1:]
            self.assertEqual(len(words)%2,0)
            for base,alternate in zip(words[::2],words[1::2]):
                self.assertIn(base,links)
                self.assertNotIn(alternate,links)
                aliases[alternate]=base
        self.assertEqual(aliases["AP_VikingAssault"],"AP_VikingFighter")
        self.assertEqual(aliases["AP_SiegeTankSieged"],"AP_SiegeTank")
        s,c,_=start("nm_47",commander="dehaka")
        messages=native_commands(s,c,1)
        self.assertIn("AP_PrimalZergling AP_DH_DehakaTrainEggZergling"," ".join(messages))
