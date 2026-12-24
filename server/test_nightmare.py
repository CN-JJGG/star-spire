from unittest.mock import patch
from test_victory_reward_optional import JourneyCase


class Nightmare(JourneyCase):
    async def test_lock(self):
        from generate import generation_options
        request=dict(version=1,mode="expedition",preset=0,commander="raynor",races=["terran"],
                     name="test",player="test",custom=dict(difficulty="easy",developer_mode=True))
        opts=generation_options(dict(request,nightmare=True))
        self.assertEqual((opts["difficulty_preset"],opts["starting_credits"],opts["victory_credit_reward_multiplier"]),(4,400,0.8))
        flags=opts["content_options"]
        self.assertEqual((flags["tech_price_5"],flags["tech_draw_limit"],flags["nightmare"]),(600,2,True))
        self.assertFalse(flags.get("developer_mode"))
        self.assertEqual(generation_options(request)["difficulty"],"easy")

    async def test_factors(self):
        import slay_boss_factors as b
        from slay_void_curse import void_curse_command
        from worlds.sc2.mission_tables import lookup_id_to_mission
        s,c,_=self.open_journey([1],[])
        cfg=c.slay_config
        cfg.update(game_mode="expedition",nightmare=True,victory_credit_reward_multiplier=0.8)
        for file in b._HOST_MAPS:
            mid=next(i for i,m in lookup_id_to_mission.items() if m.map_file==file)
            act=3 if file=="ap_salvation" else 4
            row=dict(mission_id=mid,act=act,boss=True,mutators=[])
            row=b.apply_node(row,{},cfg)
            self.assertEqual(len(set(row["mutators"])),act-1)
            self.assertIn(b.HOST,row["mutators"])
            self.assertEqual(row,b.apply_node(row,{},cfg))
            with patch.object(s,"node",return_value=row):
                self.assertEqual(set(s._effective_mutations(c,mid)),set(row["mutators"]))
                cmd=b.native_command(s,c,mid).split()
                self.assertEqual(cmd[3:],["3","2"])
                if act==4:
                    self.assertIn(b.DEHAKAS_PACK,row["mutators"])
                    self.assertIn(cmd[2],["1","2","5"])
        for act in (1,2,3):
            row=dict(mission_id=1,act=act,boss=True,mutators=[])
            self.assertEqual(len(set(b.apply_node(row,{},cfg)["mutators"])),2)
            row.update(high_risk=True,boss=False)
            count=sum(bool(b.apply_node(row,{},dict(cfg,run_seed=i))["mutators"]) for i in range(1000))
            self.assertTrue(255<count<345 if act>=2 else count==0,count)
            with patch.object(s,"node",return_value=row):
                cmd=void_curse_command(s,c,1)
                if act==1:self.assertIsNone(cmd)
                else:self.assertEqual(cmd.split()[3],"3")
        row=dict(mission_id=1,act=2,boss=False,high_risk=False)
        with patch.object(s,"node",return_value=row):
            self.assertEqual(void_curse_command(s,c,1).split()[3],"2")

    async def test_limits(self):
        import slay_checkpoint_cards as cards
        import slay_adventure_gear as gear
        import slay_battle_supplies as supplies
        import slay_meta_tech as meta
        from slay_expedition import records
        from slay_shop_stock import owned_technology_pool
        s,c,_=self.open_journey([1],[])
        c.slay_config.update(game_mode="expedition",commander_mode=True,commander_id="raynor",
                             nightmare=True,enable_potions=True,races=["terran"])
        with patch.object(s,"_persist_state",return_value=True):
            self.assertFalse(s.can_buy_shop_item(c,meta.EXTRA_OPTION))
            self.assertNotIn(meta.EXTRA_OPTION,owned_technology_pool(s,c,list(meta.TECH),s._item_table(),set()))
            row=dict(loc=1,mid=1)
            with patch.object(meta,"active_level",return_value=1):
                cards.draw(s,c,row,list(meta.TECH))
                self.assertEqual(len(row["cards"]),2)
            data=gear.gear(s,c)
            data["support"]=["tactical_2801"]*6
            records(s,c)["battle_supplies"]=dict(claimed=[],offers={})
            receipt=supplies.receive_drops(s,c,1,dict(potion="tactical_2801"))
            self.assertTrue(receipt["potion_received"])
            self.assertEqual(len(data["support"]),6)
            self.assertEqual(supplies.stored(s,c),{})
