"""Zerg talent item levels shared with the mission catalog."""
import json
from pathlib import Path

ROWS = json.loads(Path(__file__).with_suffix(".json").read_text("utf-8"))

FEEDING_CAP = 3
PERCEPTION = "Psionic Perception"
# These three upgrades are also declared in the installed base mod. Override only
# their maximum level when compiling that mod, preserving the original effects.
CATALOG_LIMITS = {
    "Base.SC2Data/GameData/SpireZergTalents.xml": {"SpireFeedingRooms": FEEDING_CAP},
    "Base.SC2Data/GameData/SpireSwarmCombat.xml": {
        ROWS[name]["upgrade"]: ROWS[name]["max_level"]
        for name in ("Progressive Resistant Colonies", "Progressive Territorial Warfare")
    },
}


def limit_catalog(data, member):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(data)
    for upgrade, cap in CATALOG_LIMITS[member].items():
        level = root.find(f"CUpgrade[@id='{upgrade}']/MaxLevel")
        if level is None:
            raise ValueError(f"Missing upgrade level: {member} / {upgrade}")
        level.set("value", str(cap))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def command(s, ctx):
    from slay_run_options import disabled_items
    counts = s._logic_owned_item_counts(ctx)
    disabled = set(disabled_items(s, ctx))
    from slay_commanders import recruitment_id
    if recruitment_id(ctx.slay_config) != "kerrigan":
        disabled.add(PERCEPTION)
    levels = [0 if name in disabled else min(limit, max(0, counts.get(name, 0), s.purchased_count(ctx, name)))
              for name, limit in [("Resource Exchange", 1), ("Progressive Feeding Rooms", FEEDING_CAP)] +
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
