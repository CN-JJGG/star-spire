from test_victory_reward_optional import JourneyCase


class ColossusTest(JourneyCase):
    async def test_pool(self):
        s, c, _ = self.open_journey([1], [])
        c.slay_config.update(races=["protoss"])
        import slay_checkpoint_cards as cards
        from slay_performance import invalidate
        from slay_features import award
        names = set(s.COLOSSUS_TECH)
        self.assertFalse(names.intersection(cards.pool(s, c)))
        s.state(c).setdefault("purchases", {})["Colossus"] = 1
        invalidate(c)
        icons = {cards.card_icon(s, n) for n in names}
        self.assertEqual(len(icons), 3)
        self.assertTrue(all(icon.is_file() for icon in icons))
        self.assertTrue(names.issubset(cards.pool(s, c, victory=True)))
        for bit, name in enumerate(s.COLOSSUS_TECH, 12):
            self.assertIn(name, cards.pool(s, c))
            self.assertTrue(cards.is_technology(s, c, name))
            award(s, c, [name])
            invalidate(c)
            self.assertEqual(s.purchased_count(c, name), 1)
            self.assertTrue(s.progression_flags(c) & (1 << bit))
            self.assertNotIn(name, cards.pool(s, c))
            self.assertFalse(s.can_buy_shop_item(c, name))
