"""Victory cards are handed to the same postbattle picker on every map."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import test_save_durability  # Set up portable imports.
from worlds.sc2.client import ArchipelagoBot, slay
from slay_assets_resolver import card_texture_key
from slay_checkpoint_cards import card_icon


class InfestedTests(unittest.IsolatedAsyncioTestCase):
    def test_card_texture(self):
        icon = card_icon(slay, "Resource Exchange")
        for path in (icon, str(icon) + ".webp"):
            self.assertEqual(card_texture_key(path), "btn-tips-resourcecaches")

    def test_postbattle_only(self):
        import slay_checkpoint_cards as cards
        from worlds.sc2.client import get_location_id
        for mid in (33, 148, 149, 42, 166, 167, 1):
            loc = get_location_id(mid, 0)
            state = {}
            rules = SimpleNamespace(state=lambda ctx: state, node=lambda *_: {"boss": True})
            ctx = SimpleNamespace(slay_config={}, checked_locations=set(), locations_for_mission_id=lambda _: [loc])
            with patch.object(cards, "primal", return_value=True), patch.object(cards, "pool", return_value=["gene"]), \
                    patch.object(cards, "transaction", side_effect=lambda s, ctx, f: f()), \
                    patch.object(cards, "draw", side_effect=lambda s, ctx, row, items: row.update(cards=items)), \
                    patch.object(cards, "panel_skill_available", return_value=True):
                cards.standard_checks(rules, ctx, mid, [loc, loc])
                self.assertIsNone(cards.active(rules, ctx, in_battle=True, mission_id=mid))
                offer = cards.active(rules, ctx)
                self.assertEqual(offer["loc"], loc)
                self.assertTrue(offer["victory"])
                offer["picked"] = "gene"
                cards.standard_checks(rules, ctx, mid, [loc])
                self.assertIsNone(cards.active(rules, ctx))

    async def test_durable_before_settlement_without_game_chat(self):
        events = []
        bot = ArchipelagoBot.__new__(ArchipelagoBot)
        bot.mission_id = 42
        bot.slay_floor_token = 1
        bot.slay_checkpoint_attempt = SimpleNamespace(locations={2})
        bot._victory_location_ids = Mock(return_value=[1])
        bot.chat_send = AsyncMock()
        bot.ctx = SimpleNamespace(slay_settle_victory=AsyncMock(side_effect=lambda: events.append("settle")))
        with patch("slay_checkpoint_attempt.prepare", side_effect=lambda *a, **k: events.append(a[4])), patch("slay_checkpoint_attempt.is_goal", return_value=False):
            await bot._report_mission_victory()
        bot.chat_send.assert_not_called()
        self.assertEqual(events, [{1, 2}, "settle"])
