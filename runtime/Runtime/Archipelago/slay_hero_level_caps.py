"""Enforce the separate Kerrigan and Stukov level acquisition limits."""
import re
from slay_unit_removal import orphaned_technology
from slay_performance import module_read

LEVEL_CAP = 100
RECKLESS_CAP = 3
HEROES = ('kerrigan', 'stukov')
STUKOV_LEVEL_ITEMS = {'slay_stukov_hero::level_' + str(n): n for n in (1, 2, 5, 10, 70)}


def level_items(s, hero='kerrigan'):
    if hero == 'stukov':
        return STUKOV_LEVEL_ITEMS
    table = s._item_table()
    cached = getattr(s, '_kerrigan_level_item_catalog', None)
    if cached is not None and cached[0] is table and cached[1] == len(table):
        return cached[2]
    result = {}
    for name, data in table.items():
        if s._is_kerrigan_level_item(name, data):
            match = re.match(r"^\s*(\d+)\s+Kerrigan Levels?\b", str(name), re.IGNORECASE)
            result[name] = max(1, int(match.group(1))) if match else 1
    s._kerrigan_level_item_catalog = (table, len(table), result)
    return result


def item_hero(s, name):
    if name in STUKOV_LEVEL_ITEMS:
        return 'stukov'
    if name in level_items(s):
        return 'kerrigan'
    return None


def item_levels(s, name, hero=None):
    hero = item_hero(s, name) if hero is None else hero
    return level_items(s, hero).get(name, 0) if hero else 0


def owned_levels(s, ctx, hero='kerrigan'):
    """Count receipts and current purchases without caching mutable purchases.

    Preserve package counts in old saves even if the final package takes
    nominal levels over the hero's cap.
    """
    if not s.enabled(ctx) or not s.state_ready(ctx):
        return 0
    raw = s._raw_logic_owned_item_counts(ctx)
    purchases = s.state(ctx).get('purchases', {})
    return sum(amount * (
        max(0, int(raw.get(name, 0)))
        + s._effective_shop_copies(name, max(0, int(purchases.get(name, 0)))))
        for name, amount in level_items(s, hero).items())


def current_levels(s, ctx, hero):
    if (hero in HEROES and getattr(ctx, 'slay_config', {}).get('commander_id') == hero
            and s.enabled(ctx) and s.state_ready(ctx)):
        from slay_commanders import kerrigan_build
        return kerrigan_build(s, ctx, hero)[0]
    return owned_levels(s, ctx, hero)


def maxed(s, ctx, hero='kerrigan'):
    return current_levels(s, ctx, hero) >= __import__("slay_overmind").level_cap(s,ctx,hero)


def research_cap(s, name, ctx=None):
    if name in s.MERCENARY_CUSTOM_UPGRADE_ITEMS:
        from slay_balance import mercenary_cap
        return mercenary_cap(s, name, ctx)
    from slay_balance import FAST_DELIVERY, raynor_mercenary
    if name == FAST_DELIVERY and raynor_mercenary(ctx):
        return 4
    if name in (s.KERRIGAN_RECKLESS_POWER, s.KERRIGAN_RECKLESS_SPEED):
        return RECKLESS_CAP
    if name in (s.SPEAR_ENERGY_REGEN, s.SPEAR_COOLDOWN_REDUCTION, s.NOVA_BOYFRIEND):
        return 3
    if name in (s.KERRIGAN_PRICE_DISCOUNT, s.SPEAR_PRICE_DISCOUNT):
        return 1
    from slay_mengsk import ITEMS
    from slay_meta_tech import TECH
    if name in TECH:
        return TECH[name][3]
    data = s._item_table().get(name)
    if name in ITEMS:
        return s._duplicate_owned_cap(name, data)
    if data is None:
        return None
    if ctx is not None:
        from slay_local_item_ids import RESEARCH_NAMES
        if name in RESEARCH_NAMES:
            return min(data.quantity, getattr(ctx, 'max_upgrade_level', 5))
    if s._is_stackable_progressive_item(name):
        return s._duplicate_owned_cap(name, data)
    # Local multi-tier research uses stable internal IDs without a Progressive prefix.
    if (data.quantity > 1 and name not in STUKOV_LEVEL_ITEMS
            and not s._is_kerrigan_level_item(name, data)):
        return s._duplicate_owned_cap(name, data)
    return None


def research_owned(s, ctx, name, owned):
    from slay_local_item_ids import RESEARCH_NAMES
    if name in RESEARCH_NAMES:
        return s.basic_research_level(ctx, name)
    # Some synthetic research exists only in the purchase ledger.
    return max(owned.get(name, 0), s.purchased_count(ctx, name))


def research_maxed(s, ctx, name, owned=None):
    cap = research_cap(s, name, ctx)
    if cap is None:
        return False
    if owned is None:
        owned = s._logic_owned_item_counts(ctx)
    return research_owned(s, ctx, name, owned) >= cap


def capped_item(s, ctx, name):
    hero = item_hero(s, name)
    return bool(hero and maxed(s, ctx, hero)) or research_maxed(s, ctx, name)


@module_read
def available(s, ctx, names, *, bundle=False):
    blocked = {hero for hero in HEROES if maxed(s, ctx, hero)}
    owned = s._logic_owned_item_counts(ctx) if s.state_ready(ctx) else {}
    return [name for name in names if (not blocked or item_hero(s, name) not in blocked)
            and not research_maxed(s, ctx, name, owned)
            and not orphaned_technology(s, ctx, name, alongside=names if bundle else ())]


def grantable(s, ctx, names):
    """Keep the package that reaches the cap and discard subsequent packages."""
    if not s.enabled(ctx) or not s.state_ready(ctx):
        return list(names)
    totals = {hero: current_levels(s, ctx, hero) for hero in HEROES}
    result = []
    granted = {}
    owned = s._logic_owned_item_counts(ctx)
    for name in names:
        cap = research_cap(s, name, ctx)
        if cap is not None:
            count = granted[name] if name in granted else research_owned(s, ctx, name, owned)
            if count >= cap:
                continue
            granted[name] = count + 1
        hero = item_hero(s, name)
        if hero:
            if totals[hero] >= __import__("slay_overmind").level_cap(s,ctx,hero):
                continue
            totals[hero] += item_levels(s, name, hero)
        result.append(name)
    return result


def install(s):
    if getattr(s, '_hero_level_caps_installed', False):
        return
    s._hero_level_caps_installed = True
    # Keep the existing Kerrigan query API available to callers and fixtures.
    s._kerrigan_level_cap_installed = True
    s.KERRIGAN_LEVEL_CAP = LEVEL_CAP
    from slay_stukov_hero import HERO_LEVEL_CAP
    s.STUKOV_LEVEL_CAP = HERO_LEVEL_CAP
    s.kerrigan_owned_levels = lambda ctx: owned_levels(s, ctx)
    s.stukov_owned_levels = lambda ctx: owned_levels(s, ctx, 'stukov')

    old_description = s.shop_entry_description
    def description(name):
        text = old_description(name)
        if item_hero(s, name) == 'kerrigan':
            from slay_expedition import lang
            text += '\n' + lang('Base maximum level: 100.', '基础等级上限为100。')
        return text
    s.shop_entry_description = description

    old_can, old_eligible = s.can_buy_shop_item, s._eligible_to_buy
    def can(ctx, name, *args, **kwargs):
        if capped_item(s, ctx, name) or orphaned_technology(s, ctx, name):
            return False
        return old_can(ctx, name, *args, **kwargs)
    def eligible(ctx, name, *, alongside=()):
        if capped_item(s, ctx, name) or orphaned_technology(s, ctx, name, alongside=alongside):
            return False
        return old_eligible(ctx, name)
    s.can_buy_shop_item, s._eligible_to_buy = can, eligible

    # These are final boundaries, after developer and persisted-stock wrappers.
    for attribute in ('shop_candidates', '_roll_shop_stock', 'shop_stock', '_duplicate_pool'):
        original = getattr(s, attribute)
        def wrap(original):
            def filtered(ctx, *args, **kwargs):
                return available(s, ctx, original(ctx, *args, **kwargs))
            return filtered
        setattr(s, attribute, wrap(original))

    old_sections, old_render, old_purchase = s.shop_sections, s.shop_render_states, s.purchase
    def sections(ctx, *args, **kwargs):
        rows = old_sections(ctx, *args, **kwargs)
        return [(title, available(s, ctx, names)) for title, names in rows]
    def render(ctx, names, *args, **kwargs):
        rows = old_render(ctx, names, *args, **kwargs)
        return {name: (count, False if capped_item(s, ctx, name) or orphaned_technology(s, ctx, name) else can_buy, cost)
                for name, (count, can_buy, cost) in rows.items()}
    def purchase(ctx, name, *args, **kwargs):
        if orphaned_technology(s, ctx, name):
            from slay_expedition import lang
            return False, lang('No remaining unit can use this technology.', '当前没有可使用该科技的兵种。')
        if capped_item(s, ctx, name):
            from slay_expedition import lang
            return False, lang('Level or stack limit reached.', '已达到等级或层数上限。')
        return old_purchase(ctx, name, *args, **kwargs)
    s.shop_sections, s.shop_render_states, s.purchase = sections, render, purchase

    import slay_features as features
    import slay_expedition as expedition
    from slay_performance import invalidate
    old_award, old_grant = features.award, expedition.grant
    def award(module, ctx, names):
        kept = grantable(module, ctx, names)
        if kept:
            result = old_award(module, ctx, kept)
            invalidate(ctx)
            return result
    def grant(module, ctx, names):
        kept = grantable(module, ctx, dict.fromkeys(names))
        if kept:
            return old_grant(module, ctx, kept)
    features.award, expedition.grant = award, grant

    old_pool, old_types = expedition.reward_pool, expedition.reward_pool_types
    expedition.reward_pool = lambda module, ctx: available(module, ctx, old_pool(module, ctx))
    expedition.reward_pool_types = lambda module, ctx: set(available(module, ctx, old_types(module, ctx)))
    old_checkpoint = expedition.checkpoint_item_reward
    def checkpoint_item_reward(module, ctx, name, key):
        if capped_item(module, ctx, name):
            return {'kind': 'credits', 'amount': max(0, int(ctx.slay_config.get('item_credit_reward', 50)))}
        return old_checkpoint(module, ctx, name, key)
    expedition.checkpoint_item_reward = checkpoint_item_reward

    # Reserved supply and gift choices are rechecked when displayed and claimed.
    old_chests, old_gifts = features.chest_offers, expedition.gift_options
    def chests(ctx, *args, **kwargs):
        return available(s, ctx, old_chests(ctx, *args, **kwargs))
    def gifts(module, ctx, *args, **kwargs):
        rows = old_gifts(module, ctx, *args, **kwargs)
        return [dict(row, items=available(module, ctx, row['items'], bundle=True)) if 'items' in row else row
                for row in rows]
    features.chest_offers, expedition.gift_options = chests, gifts
