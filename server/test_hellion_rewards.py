from test_victory_reward_optional import JourneyCase


class HellionRecruitTest(JourneyCase):
    async def test_hellion_includes_morph(self):
        import slay_commanders as cmd
        import slay_raynor_bar as bar
        import slay_initial_relics as relics
        import slay_relic_expansion as gifts
        from slay_performance import invalidate
        s,c,_ = self.open_journey([1],[])
        c.slay_config.update(commander_mode=True,commander_id="raynor",races=["terran"],enable_relics=True)
        cmd.initialize(s,c)
        self.assertIn("Hellion",cmd.recruitment(s,c)[1])
        self.assertNotIn(cmd.HELLBAT,cmd.RAYNOR_UNITS)
        self.assertNotIn("recruit:"+cmd.HELLBAT,dict(bar.pool(s,c,{})))
        self.assertNotIn(cmd.HELLBAT,gifts.unowned_gift_units(s,c))
        self.assertIn("Hellion",gifts.unowned_gift_units(s,c))
        gifts.choice(s,c,"vajra",[cmd.HELLBAT,"Hellion"])
        q=self.open_rewards(s,c)
        self.assertEqual(q.pending()[1],1)
        offer=q.offer()
        self.assertEqual(offer["layout"],"cards")
        self.assertTrue(all(x["unit"] and x["icon"] for x in offer["options"]))
        self.assertNotIn([cmd.HELLBAT],relics.pending(s,c)[0]["options"])
        self.assertTrue(q.submit(offer["options"][0]["id"]))
        self.assertEqual(q.pending()[1],0)
        for existing in (0,1):
            bought=s.state(c).setdefault("purchases",{})
            bought["Hellion"]=existing
            bought[cmd.HELLBAT]=1
            invalidate(c)
            cmd.initialize(s,c)
            bought=s.state(c)["purchases"]
            self.assertEqual(bought["Hellion"],1)
            self.assertNotIn(cmd.HELLBAT,bought)
            self.assertNotIn(cmd.HELLBAT,cmd.recruitment(s,c)[1])
            self.assertEqual(s._logic_owned_item_counts(c)[cmd.HELLBAT],1)
            items=[]
            s.augment_network_items(c,items,s._item_table())
            self.assertEqual(sum(x.item==s._item_table()[cmd.HELLBAT].code for x in items),1)

    async def test_relic_cards(self):
        import slay_initial_relics as relics
        import slay_relic_expansion as gifts
        s,c,_ = self.open_journey([1],[])
        c.slay_config.update(commander_mode=True,commander_id="raynor",races=["terran"],enable_relics=True)
        self.assertNotIn("Sensor Tower",gifts.unowned_gift_units(s,c))
        relics.queue_choice(s,c,"scroll_case",[["Hellion","Goliath"],["Viking","Reaper"]])
        gifts.choice(s,c,"whistle_candy",["Combat Shield (Marine)"])
        q=self.open_rewards(s,c)
        self.assertEqual(q.pending()[1],2)
        first=q.offer()
        self.assertEqual(first["layout"],"cards")
        self.assertIn("＋",first["options"][0]["title"])
        self.assertTrue(q.submit(first["options"][0]["id"]))
        self.assertFalse(q.submit(first["options"][0]["id"]))
        self.assertEqual(q.pending()[1],1)
        self.assertEqual(q.offer()["layout"],"cards")
