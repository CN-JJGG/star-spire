"""Commander roster shared by random event and relic unit unlocks."""
from functools import lru_cache


@lru_cache(maxsize=12)
def _roster(rules, commander):
    from slay_commanders import RECRUIT_INTERVAL, recruit_roster
    if commander in RECRUIT_INTERVAL:
        return frozenset(recruit_roster(rules, commander))
    if commander == "dehaka":
        from slay_dehaka_genetics import shop_units, starting_units
        return frozenset(row["item"] for row in starting_units() + shop_units())
    from slay_commander_ui import supply_groups
    return frozenset(supply_groups(rules, commander)["units"])


def roster(rules, ctx):
    from slay_commanders import definition
    if not definition(ctx):
        return None
    return _roster(rules, ctx.slay_config["commander_id"])


def available(rules, ctx, names):
    counts = rules._logic_owned_item_counts(ctx)
    return sorted(n for n in names if not counts.get(n, 0)
                  and rules.can_buy_shop_item(ctx, n))
