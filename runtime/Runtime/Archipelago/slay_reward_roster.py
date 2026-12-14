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


def complete_roster(s, ctx):
    """All commander units, including advanced permissions and defensive buildings."""
    from slay_commanders import COMMANDERS, starting_defenses, imperial_permissions, raynor_permissions, BROOD_WAR_MERCS
    commander=ctx.slay_config.get("commander_id")
    members=set(roster(s,ctx) or ())
    if commander in COMMANDERS:
        members.update(starting_defenses(COMMANDERS[commander]))
    if commander=="mengsk":members.update(imperial_permissions())
    if commander=="raynor":members.update(raynor_permissions(s))
    if commander=="kerrigan":members.update(BROOD_WAR_MERCS)
    if commander=="stukov":
        from slay_stukov_culture import ADVANCED,mercenaries
        members.update(ADVANCED,mercenaries())
    return members


def available(rules, ctx, names):
    counts = rules._logic_owned_item_counts(ctx)
    return sorted(n for n in names if not counts.get(n, 0)
                  and rules.can_buy_shop_item(ctx, n))
