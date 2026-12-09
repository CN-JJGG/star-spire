"""Zerg talent item levels shared with the mission catalog."""
import json
from pathlib import Path

ROWS = json.loads(Path(__file__).with_suffix(".json").read_text("utf-8"))

def command(s, ctx):
    from slay_run_options import disabled_items
    counts = s._logic_owned_item_counts(ctx)
    disabled = set(disabled_items(s, ctx))
    levels = [0 if name in disabled else min(limit, max(counts.get(name, 0), s.purchased_count(ctx, name)))
              for name, limit in [("Resource Exchange", 1), ("Progressive Feeding Rooms", 10)] +
              [(k, r["max_level"]) for k, r in sorted(ROWS.items(), key=lambda pair: pair[1]["code"])]]
    # Use a single short payload so late entries survive the game chat transport.
    return "?SlayZergResearch @" + "".join(format(level, "X") for level in levels)

async def sync(bot):
    if not (bot.setup_done and bot.slay_engine_ready and bot.slay_extensions_ready):
        return
    revision = getattr(bot.ctx, "slay_item_revision", 0)
    if revision == getattr(bot, "slay_zerg_research_revision", None):
        return
    from worlds.sc2 import slay_the_starcraft as s
    from slay_performance import read_scope
    if s.enabled(bot.ctx) and s.state_ready(bot.ctx):
        from slay_checkpoint_attempt import battle_view
        with battle_view(s, bot), read_scope(bot.ctx):
            current = command(s, bot.ctx)
        if current != getattr(bot, "slay_zerg_research_command", None):
            await bot.chat_send(current)
            bot.slay_zerg_research_command = current
        bot.slay_zerg_research_revision = revision
