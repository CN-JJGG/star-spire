from unittest.mock import patch
import json
from pathlib import Path

import test_initial_shop
from test_victory_reward_optional import JourneyCase


class Economy(JourneyCase):
    async def test_mandate_seal_starting_credits(self):
        import slay_commanders as officers
        s, c, _ = self.open_journey([], [])
        c.slay_config.update(game_mode="expedition", commander_mode=True, commander_id="mengsk")
        for mode, officer, expected in (("adventure", "mengsk", 900), ("expedition", "mengsk", 900),
                                        ("endless", "mengsk", 400), ("adventure", "raynor", 400)):
            run = dict(c.slay_config, game_mode=mode, commander_id=officer, starting_credits=400)
            officers.apply_starting_credits(run)
            officers.apply_starting_credits(run)
            self.assertEqual(run["starting_credits"], expected)
        c.slay_config.update(starting_credits=400, nightmare=True)
        officers.apply_starting_credits(c.slay_config)
        with patch.object(s, "_persist_state"):
            officers.initialize(s, c)
            officers.initialize(s, c)
            self.assertTrue(officers.active(s, c, "commander_mandate_seal"))
            self.assertEqual(s.credits(c), 900)
            rooms = s.state(c)["rooms"]
            self.assertNotIn("credit_bonus", rooms)
            # A legacy game already received its relic but lost the entire credit entry.
            c.slay_config.pop("mandate_seal_bonus")
            c.slay_config["starting_credits"] = 400
            for net in (500, 0, -80):
                rooms["credit_bonus"] = net
                officers.initialize(s, c)
                self.assertEqual(s.credits(c), 400 + net)
            del rooms["credit_bonus"]
            officers.initialize(s, c)
            officers.initialize(s, c)
            self.assertEqual(s.credits(c), 900)

    async def test_defaults(self):
        import generate
        import slay_raynor_bounty as bounty
        from slay_web.difficulties import validate_preset
        web = Path(__file__).resolve().parents[1] / "apps/web/src/screens/setup/presets.json"
        self.assertEqual(json.loads(web.read_text("utf8")), generate.presets())
        for i, start in enumerate([2650,2100,1500,450,400,400]):
            p = generate.resolve_difficulty("expedition", i, None)["values"]
            self.assertEqual((p["starting_credits"],p["tech_draw_limit"]), (start,2 if i in (4,5) else 3))
        for n in (0,1,20):
            data=dict(difficulty="hard",tech_draw_limit=n)
            validate_preset(dict(Mode="expedition",Data=data,Name="test",Index=2))
            self.assertEqual(generate.difficulty_options("expedition",2,data)["content_options"]["tech_draw_limit"],n)
        for n in (-1,21,True,1.5):
            with self.assertRaises(ValueError):
                generate.difficulty_options("adventure",2,dict(difficulty="hard",tech_draw_limit=n))
        for wins,p in [(0,6),(4,18),(9,32)]:
            weights=dict(bounty._tier_weights(wins))
            self.assertEqual((sum(weights.values()),weights[4]+weights[5]),(100,p))

    async def test_chests(self):
        import slay_expedition as ex
        s,c,_=self.open_journey([1],[])
        c.slay_config.update(game_mode="expedition")
        with patch.object(s,"can_launch",return_value=True),patch.object(s,"_persist_state",return_value=True):
            for act in range(1,5):
                c.slay_config["nodes"][str(act)]=dict(room_type="chest",act=act,layer=act*10)
                for _ in range(2):
                    ex.enter_cache(c,act)
                self.assertEqual(s.state(c)["rooms"]["credit_bonus"],sum([250,300,350,400][:act]))

    async def test_draws(self):
        from worlds.sc2.client import get_location_id
        import slay_expedition as ex
        import slay_checkpoint_cards as cards
        s,c,_=self.open_journey([1,2],[1])
        c.slay_config.update(game_mode="expedition",commander_mode=True,commander_id="raynor",tech_draw_limit=2)
        self.assertEqual(cards.charges(s,c),3)
        locs=[get_location_id(1,i) for i in range(4)]
        name="Progressive Stimpack (Marine)"
        plan={f"1:{loc}":name for loc in locs}
        with patch.object(ex,"checkpoint_plan",return_value=plan),patch.object(cards,"pool",return_value=[name]),patch.object(s,"_persist_state",return_value=True):
            ex.checkpoint(c,1,locs[1:])
            ex.checkpoint(c,1,locs)
            self.assertEqual(len(cards.rows(s,c)),2)
            self.assertEqual(s.state(c)["rooms"]["credit_bonus"],100)
            self.assertFalse(cards.limit_reached(s,c,2))
            self.assertTrue(cards.limit_reached(s,c,1))
            self.assertEqual(cards.charges(s,c),3)


    async def test_primal_cap(self):
        from worlds.sc2.client import get_location_id
        import slay_expedition as ex
        import slay_checkpoint_cards as cards
        import slay_dehaka_genetics as genes
        s,c,_=self.open_journey([1],[])
        c.slay_config.update(game_mode="expedition",commander_mode=True,commander_id="dehaka",tech_draw_limit=1)
        locs=[get_location_id(1,i) for i in range(3)]
        plan={f"1:{loc}":dict(kind="dehaka_organ") for loc in locs}
        with patch.object(s,"_persist_state",return_value=True):
            genes.checkpoint(s,c,1,locs[1:],plan)
            genes.checkpoint(s,c,1,locs,plan)
            self.assertEqual(len(cards.rows(s,c)),1)
            self.assertEqual(s.state(c)["rooms"]["credit_bonus"],100)
            self.assertEqual(genes.state(s,c)["checkpoints"]["1"],1)

    async def test_drop_chance(self):
        import slay_expedition as ex
        import slay_battle_supplies as supplies
        s,c,_=self.open_journey([1,2,3],[1,2,3])
        data=ex.records(s,c).setdefault("battle_supplies",dict(claimed=[],offers={}))
        with patch.object(supplies,"completed_battles",return_value=[1,2,3]),patch("random.Random.randrange",side_effect=[20,40,59]):
            rolls=supplies._roll_drops(s,c)
            self.assertEqual([rolls[str(i)]["potion_chance"] for i in (1,2,3)],[20,40,60])
            self.assertEqual(data["potion_chance"],20)
            self.assertEqual(supplies.remaining_rerolls(s,c,{}),0)


class Shop(test_initial_shop.ShopPurchaseStockTest):
    def test_custom_tech_purchase(self):
        import generate
        from slay_web.difficulties import validate_preset
        from slay_balance import tech_prices
        from slay_meta_tech import SHOP_CODE
        s,c=self.rules,self.ctx
        for i in range(6):
            c.slay_config.update(generate.difficulty_options("expedition",i,None)["content_options"])
            expected=(150,250,350,450,600) if i in (4,5) else (100,150,250,300,400)
            self.assertEqual(tech_prices(c),expected)
            for row in self.shop.snapshot()["rows"]:
                if row["category"]=="technology":
                    self.assertEqual(row["price"],expected[row["quality"]-1],row["itemId"])
        data=dict(difficulty="brutal",tech_price_1=177,tech_price_5=788)
        validate_preset(dict(Mode="expedition",Data=data,Name="test",Index=4))
        c.slay_config.update(generate.difficulty_options("expedition",4,data)["content_options"])
        self.assertEqual(tech_prices(c),(177,250,350,450,788))
        offer=next(r for r in self.shop.snapshot()["rows"] if r["itemId"]==SHOP_CODE)
        self.assertEqual(offer["price"],177)
        before=s.state(c).get("spent",0)
        self.assertTrue(self.shop.buy(offer["token"])[0])
        self.assertEqual(s.state(c)["spent"],before+177)
        for invalid in (True,0,-10,1.5,1000001):
            with self.assertRaises(ValueError):
                generate.difficulty_options("expedition",4,dict(data,tech_price_1=invalid))

    def test_refresh_and_prices(self):
        from slay_item_quality import grade
        from slay_meta_tech import TECH
        s,c=self.rules,self.ctx
        for name in [*TECH,*s.COLOSSUS_TECH,"Progressive Stimpack (Marine)"]:
            self.assertEqual(s.price_for_item(name,c),[0,100,150,250,300,400][grade(s,name)],name)
        for fee in (250,400,600,600):
            snap=self.shop.snapshot()
            self.assertEqual(snap["refreshPrice"],fee)
            for row in snap["rows"]:
                if row["category"]=="technology":
                    self.assertEqual(row["price"],[0,100,150,250,300,400][row["quality"]],row["itemId"])
            before=s.state(c).get("spent",0)
            self.assertTrue(self.shop.refresh(snap["refreshToken"])[0])
            self.assertEqual(s.state(c)["spent"],before+fee)
        with patch.object(s,"chosen_path",return_value=[2]):
            self.assertEqual(self.shop.refresh_price(),250)
