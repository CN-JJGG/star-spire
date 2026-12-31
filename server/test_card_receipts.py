"""Exercise replayed map signals against the real checkpoint ledger."""
from types import SimpleNamespace
from unittest.mock import patch
from test_victory_reward_optional import JourneyCase
import slay_checkpoint_cards as cards


class CardReceiptTests(JourneyCase):
    async def asyncSetUp(self):
        self.s, self.c, _ = self.open_journey(chosen=[1], completed=[])
        self.c.slay_config.update(commander_mode=True, commander_id="mengsk", game_mode="expedition")
        self.bot = SimpleNamespace(ctx=self.c, slay_card_sent=12)
        self.enterContext(patch.object(self.s, "_persist_state", return_value=True))
        self.enterContext(patch.object(cards, "reconcile"))
        self.enterContext(patch.object(cards, "charges", return_value=15))
        self.names = ["Stimpack (Marine)"]
        self.enterContext(patch.object(cards, "pool", return_value=self.names))
        book = cards.ledger(self.s, self.c)
        book["serial"] = 12
        book["missions"]["42"] = dict(loc=42, mid=1, cards=self.names[:], token=12)

    def tick(self, choice, token=12):
        # Simulate unrelated energy and shield changes between frames.
        controller = SimpleNamespace(energy=7, shield=5, energy_max=4096+token, shield_max=16+choice)
        return cards._tick_commands(self.bot, self.s, controller, mission_id=1)

    async def test_idle_and_duplicate_purchase(self):
        self.assertEqual(self.tick(0), (12, []))
        with patch("slay_features.award") as award:
            self.assertEqual(self.tick(1), (0, ["?STclose"]))
            self.bot.slay_card_sent = 0
            self.assertEqual(self.tick(1), (0, ["?STclose"]))
            award.assert_called_once_with(self.s, self.c, self.names)
        self.assertEqual(cards.ledger(self.s, self.c)["spent"], 0)

    async def test_duplicate_reroll_is_not_charged_twice(self):
        new, commands = self.tick(5)
        self.assertEqual(new, 13)
        self.assertIn("?STshow 13 15", commands)
        self.bot.slay_card_sent = new
        self.assertEqual(self.tick(5), (new, commands))
        self.assertEqual(cards.ledger(self.s, self.c)["spent"], 1)
        self.bot.slay_card_retry_after = float("inf")
        self.assertEqual(self.tick(5), (new, []))
        self.assertEqual(self.tick(0, new), (new, []))

    async def test_timeout_leaves_reward_for_postbattle(self):
        self.assertEqual(self.tick(6), (0, ["?STclose"]))
        self.assertIsNone(cards.active(self.s, self.c, in_battle=True))
        self.assertEqual(cards.active(self.s, self.c)["cards"], self.names)
        self.assertEqual(cards.ledger(self.s, self.c)["spent"], 0)
        self.assertEqual(cards._selection(SimpleNamespace(energy=12, shield=5)), (12, 5))

    async def test_timeout_after_reconnect_clears_stale_signal(self):
        self.bot.slay_card_sent = 0
        self.assertEqual(self.tick(6), (0, ["?STclose"]))
        self.assertEqual(self.tick(6), (0, ["?STclose"]))
        self.bot.slay_card_retry_after = float("inf")
        self.assertEqual(self.tick(6), (0, []))
        self.assertEqual(self.tick(0, 0), (0, []))
        self.assertEqual(cards.active(self.s, self.c)["cards"], self.names)

    async def test_stale_timeout_cannot_defer_another_offer(self):
        self.assertEqual(self.tick(6, 11), (12, []))
        self.assertEqual(cards.active(self.s, self.c, in_battle=True)["token"], 12)

    async def test_rejected_choice_reopens_offered_cards(self):
        new, commands = self.tick(4)
        self.assertEqual(new, 12)
        self.assertIn("?STshow 12 15", commands)
        self.assertEqual(cards.ledger(self.s, self.c)["spent"], 0)
