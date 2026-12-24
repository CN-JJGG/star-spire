from test_victory_reward_optional import JourneyCase
from unittest.mock import patch


class AnvilTest(JourneyCase):
    async def test_anvil(self):
        import slay_relic_expansion as relic
        from slay_features import related_tech
        from slay_local_item_ids import RESEARCH_NAMES
        from slay_performance import invalidate
        s,c,_ = self.open_journey([1],[])
        purchases = s.state(c).setdefault("purchases", {})
        purchases["Marine"] = 1
        invalidate(c)
        names = [n for n,_ in related_tech(c,"Marine") if n not in RESEARCH_NAMES]
        self.assertIn("Progressive Stimpack (Marine)", names)
        purchases.update({n:1 for n in names[1:]})
        invalidate(c)
        self.assertEqual(relic.full_tech_unit_count(s,c),0)
        snap = {"sources":[{"name":"relic::anvil"}], "expansion_tech":[names[0]]}
        with patch("slay_gear_rules.mission_snapshot",return_value=snap):
            self.assertIn("?SlayRelics2 32 0 1 0 0 0 0",relic.native_commands(s,c,1))
        purchases[names[0]]=1
        invalidate(c)
        self.assertEqual(list(relic.full_tech_units(s,c)),["Marine"])
        snap["expansion_tech"]=[]
        with patch("slay_gear_rules.mission_snapshot",return_value=snap):
            self.assertIn("?SlayRelics2 32 0 1 0 0 0 0",relic.native_commands(s,c,1))
            with patch.object(relic,"full_tech_unit_count",return_value=10):
                self.assertIn("?SlayRelics2 32 0 8 0 0 0 0",relic.native_commands(s,c,1))
            snap["sources"].append({"name":"relic::mini_cannon"})
            self.assertTrue(any(cmd.startswith("?SlayRelicFull ") and "Marine" in cmd
                                for cmd in relic.native_commands(s,c,1)))

