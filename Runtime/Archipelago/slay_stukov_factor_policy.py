"""Retired hero blessing and migrated trade-off mutations.

Keep the existing native bit positions so old mission snapshots remain readable.
Classification and legacy-state migration live here rather than reallocating bits.
"""
from collections.abc import Mapping
from copy import deepcopy


TRADEOFF_MUTATIONS = frozenset(('glass_cannons', 'horde_mode'))
REMOVED_BLESSINGS = frozenset(('general',))


def _effects(value):
    if not isinstance(value, (list, tuple, set, frozenset)):
        return []
    return list(dict.fromkeys(str(x) for x in value))


def migrate_state(value):
    """Migrate old blessings before the normal sanitizer drops their old kind."""
    if not isinstance(value, Mapping):
        return value
    result = deepcopy(dict(value))
    old = _effects(result.get('permanent_blessings'))
    result['permanent_blessings'] = [
        x for x in old if x not in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS]
    result['permanent_mutations'] = list(dict.fromkeys(
        _effects(result.get('permanent_mutations')) +
        [x for x in old if x in TRADEOFF_MUTATIONS]))
    # Temporary blessings are mission keyed. Preserve that key convention.
    temporary = result.get('temporary_blessings')
    if isinstance(temporary, Mapping):
        previous = result.get('temporary_mutations')
        migrated = dict(previous) if isinstance(previous, Mapping) else {}
        cleaned = {}
        for mid, effects in temporary.items():
            old = _effects(effects)
            cleaned[mid] = [x for x in old if x not in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS]
            additions = [x for x in old if x in TRADEOFF_MUTATIONS]
            if additions:
                migrated[mid] = list(dict.fromkeys(_effects(migrated.get(mid)) + additions))
        result['temporary_blessings'] = cleaned
        result['temporary_mutations'] = migrated
    if 'test_effects_next' in result:
        result['test_effects_next'] = [x for x in _effects(result['test_effects_next'])
                                       if x not in REMOVED_BLESSINGS]
    # Retired debug selections must not re-enable a retired blessing.
    overrides = result.get('test_mission_overrides')
    if isinstance(overrides, Mapping):
        for row in overrides.values():
            if isinstance(row, dict):
                row['effects'] = [x for x in _effects(row.get('effects'))
                                  if x not in REMOVED_BLESSINGS]
    return result


def _legacy_mutations(s, ctx, mission_id, include_node=True):
    data = s.node(ctx, int(mission_id)) or {}
    result = ([x for x in _effects(data.get('blessings')) if x in TRADEOFF_MUTATIONS]
              if include_node else [])
    if s.enabled(ctx) and s.state_ready(ctx):
        state = s.state(ctx)
        result.extend(x for x in _effects(state.get('permanent_blessings'))
                      if x in TRADEOFF_MUTATIONS)
        for key in ('temporary_blessings', 'temporary_mutations'):
            temporary = state.get(key)
            if isinstance(temporary, Mapping):
                values = temporary.get(str(int(mission_id)), temporary.get(int(mission_id), []))
                result.extend(x for x in _effects(values) if x in TRADEOFF_MUTATIONS)
    return list(dict.fromkeys(result))


def reconcile_node(s, ctx, row, mid):
    """Correct pre-migration slots and use the same severity total for briefing and payout."""
    import random
    blessings = _effects(row.get('blessings'))
    mutations = _effects(row.get('mutators'))
    if not (set(blessings) | set(mutations)) & (TRADEOFF_MUTATIONS | REMOVED_BLESSINGS):
        return row
    config = ctx.slay_config
    allowed = bool(row.get('high_risk') or row.get('boss'))
    legacy = [e for e in blessings if e in TRADEOFF_MUTATIONS]
    clean = [e for e in blessings if e not in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS]
    current = [e for e in mutations if allowed or e not in TRADEOFF_MUTATIONS]
    if not allowed and (legacy or len(current) != len(mutations)):
        gen = getattr(ctx, '_slay_legacy_factor_generator', None)
        if gen is None:
            gen = ctx._slay_legacy_factor_generator = s._generator_module()
        if gen is not None:
            rng = random.Random(f"{config.get('run_seed')}:tradeoff-repair:{mid}")
            from worlds.sc2.mission_tables import lookup_id_to_mission, MissionFlag
            native = lookup_id_to_mission.get(int(mid))
            name = row.get('mission_name', '')
            model = dict(row, name=name, short_name=name.split(' (')[0], blessings=clean, mutators=current,
                         timed_defense=bool(native and MissionFlag.TimedDefense in native.flags))
            excluded, excluded_help = gen._effect_exclusions_for_mission(model)
            for _ in range(len(mutations) - len(current)):
                pool = sorted(e for e in gen.MUTATORS if e not in set(current) | excluded | gen.DEFERRED_EFFECTS | TRADEOFF_MUTATIONS
                              and gen.MUTATORS[e] < 4 and gen.mutation_compatible(e, current)
                              and not (e == 'squishy' and set(clean) & gen.ARMOR_GRANTING_BLESSINGS))
                if pool:
                    current.append(rng.choice(pool))
            for _ in legacy:
                pool = sorted(set(gen.BLESSINGS) - set(clean) - excluded_help -
                              (gen.ARMOR_GRANTING_BLESSINGS if 'squishy' in current else set()) -
                              (set(gen.PROPAGATOR_CONFLICT_BLESSINGS) if 'coop_propagators' in current else set()))
                if pool:
                    clean.append(rng.choice(pool))
    elif allowed:
        current = list(dict.fromkeys(current + legacy))
    value = sum(s.GOLDEN_GOOSE_MUTATIONS.get(e, 0) for e in current)
    base = (300, 300, 400, 500, 500)[max(0, min(4, int(row.get('mission_pool', 0))))]
    reward = round((base + value * 25) * max(0, float(config.get('victory_credit_reward_multiplier', 1))))
    if (clean == blessings and current == mutations and value == row.get('mutation_value')
            and reward == row.get('credit_reward')):
        return row
    return dict(row, blessings=clean, mutators=current, mutation_value=value,
                blessing_value=sum(s.BLESSING_SEVERITY.get(e, 0) for e in clean), credit_reward=reward)


def install(s):
    if getattr(s, '_stukov_factor_policy_installed', False):
        return
    s._stukov_factor_policy_installed = True
    for effect in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS:
        s.BLESSING_SEVERITY.pop(effect, None)
    for effect in TRADEOFF_MUTATIONS:
        s.GOLDEN_GOOSE_MUTATIONS[effect] = 5
    s.DISABLED_MUTATIONS = set(s.DISABLED_MUTATIONS) | REMOVED_BLESSINGS
    rows = getattr(s, '_EFFECT_CATALOG_ROWS', {})
    for effect in TRADEOFF_MUTATIONS:
        title = s.EFFECT_DISPLAY_NAMES[effect]
        row = rows.pop((title, 'blessing'), None) or rows.get((title, 'mutation')) or {}
        rows[(title, 'mutation')] = dict(row, Title=title,
            **{'Mutation or Blessing': 'Mutation', 'Severity': '5'})
    title = getattr(s, '_EFFECT_CATALOG_TITLE_ALIASES', {}).get('general', '(hero) Commander')
    rows.pop((title, 'blessing'), None)

    old_sanitize = s._sanitize_state
    def sanitize(value):
        migrated = migrate_state(value)
        result = old_sanitize(migrated)
        # The older sanitizer does not know this optional mission-keyed field.
        if isinstance(migrated, Mapping) and isinstance(result, dict):
            temporary = migrated.get('temporary_mutations')
            if isinstance(temporary, Mapping):
                result['temporary_mutations'] = {
                    str(mid): [x for x in _effects(values) if x in TRADEOFF_MUTATIONS]
                    for mid, values in temporary.items()}
        return result
    s._sanitize_state = sanitize

    old_nodes = getattr(s, '_merged_nodes', None)
    if old_nodes is not None:
        def merged_nodes(ctx):
            current = old_nodes(ctx)
            result = dict(current)
            for mid, row in current.items():
                result[mid] = reconcile_node(s, ctx, row, mid)
            return result
        s._merged_nodes = merged_nodes

    old_allowed = s._blessing_allowed_for_mission
    def blessing_allowed(ctx, mid, effect):
        return (effect not in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS and
                old_allowed(ctx, mid, effect))
    s._blessing_allowed_for_mission = blessing_allowed

    old_blessings = s._effective_blessings
    def blessings(ctx, mid):
        return [x for x in old_blessings(ctx, mid)
                if x not in TRADEOFF_MUTATIONS | REMOVED_BLESSINGS]
    s._effective_blessings = blessings

    old_mutations = s._effective_mutations
    def mutations(ctx, mid):
        result = list(old_mutations(ctx, mid))
        override = s._test_override_for_mission(ctx, mid)
        result.extend(_legacy_mutations(s, ctx, mid, not override.get('clear')))
        return list(dict.fromkeys(x for x in result
            if x not in REMOVED_BLESSINGS and s._mutation_allowed_for_mission(ctx, mid, x)))
    s._effective_mutations = mutations

    old_boons = s._permanent_boon_effects
    s._permanent_boon_effects = lambda ctx: [
        x for x in old_boons(ctx) if x not in REMOVED_BLESSINGS]
    old_aliases = s._test_effect_aliases
    s._test_effect_aliases = lambda: {
        key: value for key, value in old_aliases().items() if value not in REMOVED_BLESSINGS}
    old_masks = s.effect_masks_for_mission
    general_bank, general_bit = s.EFFECT_BANK_BITS['general']
    def masks(ctx, mid):
        values = list(old_masks(ctx, mid))
        values[general_bank] &= ~general_bit
        return tuple(values)
    s.effect_masks_for_mission = masks

