import test_save_durability, unittest
from types import SimpleNamespace
from worlds.sc2 import slay_the_starcraft as rules
import slay_commanders as cm, slay_reward_roster as rr, slay_progression_rules as pr
from unittest.mock import patch
from generate import difficulty_options

class DeveloperOpeningTest(unittest.TestCase):
    def test_opening(self):
        for mode in ('adventure','expedition','endless'):
            self.assertTrue(difficulty_options(mode,2,dict(difficulty='hard',developer_all_units=True))['content_options']['developer_all_units'])
        for cid in cm.RECRUIT_INTERVAL:
            ctx=SimpleNamespace(slay_config=dict(commander_mode=True,game_mode='expedition',commander_id=cid,developer_all_units=True,stukov_experiments=cid=='stukov'),slay_state={})
            with patch.object(rules,'state',lambda c:c.slay_state),patch.object(rules,'_logic_owned_item_counts',lambda c:c.slay_state.get('purchases',{})):
                cm.grant_loadout(rules,ctx,cm.COMMANDERS[cid])
                expected=rr.complete_roster(rules,ctx)
                self.assertFalse(expected-set(ctx.slay_state['purchases']))
                self.assertTrue(all(x==1 for x in ctx.slay_state['purchases'].values()))
                self.assertGreater(len(expected), 10)
                cm.data(rules,ctx)['initialized']=True
                ctx.slay_state['purchases'].clear()
                cm.grant_loadout(rules,ctx,cm.COMMANDERS[cid])
                self.assertLess(len(ctx.slay_state['purchases']),len(expected))

    def test_endless(self):
        ctx=SimpleNamespace(slay_config=dict(game_mode="endless",races=["terran"],developer_all_units=True),slay_state={})
        with patch.object(rules,'state_ready',lambda c:True),patch.object(rules,'state',lambda c:c.slay_state),patch.object(rules,'_logic_owned_item_counts',lambda c:{}),patch.object(rules,'_persist_state',lambda c:True):
            pr.initialize_opening(rules,ctx)
            pr.initialize_opening(rules,ctx)
            purchases=ctx.slay_state['purchases']
            self.assertFalse(set(purchases).intersection(cm.BUILDING_TECH))
            self.assertEqual(purchases['Marine'],1)
            self.assertNotIn('Zealot',purchases)
            self.assertNotIn('Zergling',purchases)
