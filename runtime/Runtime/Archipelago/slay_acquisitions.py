"""Unified acquisition notices for units, technologies, relics and consumables.

Every unit/technology grant ends in ``slay_features.award`` and every
relic/consumable grant in ``slay_adventure_gear.add_gear``, including the
side effects those two trigger (giant capsules, jade charms, silver furnace,
consumable cases, nested gear). Wrapping those funnels once records only real
acquisitions into a queue kept on ``ctx``; the session drains that queue into
one ``acquired`` frame. Nothing is written to ``s.state(ctx)``, so loading a
save or reconnecting a window can never replay a notice.
"""
from __future__ import annotations

QUEUE = '_slay_acq_queue'
SOURCES = '_slay_acq_sources'

# The funnels captured at install time; wrapping twice would double every entry.
_AWARD = None
_ADD_GEAR = None


def _queue(ctx):
    queue = getattr(ctx, QUEUE, None)
    if queue is None:
        queue = []
        setattr(ctx, QUEUE, queue)
    return queue


def _sources(ctx):
    stack = getattr(ctx, SOURCES, None)
    if stack is None:
        stack = []
        setattr(ctx, SOURCES, stack)
    return stack


def current_source(ctx):
    """Display name of the acquisition being applied right now, if any."""
    stack = getattr(ctx, SOURCES, None)
    return stack[-1] if stack else None


def _ready(s, ctx):
    try:
        return bool(s.state_ready(ctx))
    except Exception:
        return False


def _safe(function, *args, **kwargs):
    """Notification details are cosmetic; they must never break a grant."""
    try:
        return function(*args, **kwargs)
    except Exception:
        return None


def _gear_fields(s, name, prefix, effect):
    from slay_adventure_gear import POTION, effect_description, title
    from slay_battle_potions import is_combat
    from inventory import item_visuals
    kind = 'relic'
    if prefix == POTION:
        kind = 'support' if _safe(is_combat, effect) else 'potion'
    fields = dict(kind=kind)
    label = _safe(title, s, name)
    if label:
        fields['name'] = str(label)
    text = _safe(effect_description, s, name)
    if text:
        fields['description'] = str(text)
    visuals = _safe(item_visuals, s, name) or {}
    icon = _safe(lambda: str(visuals.get('icon') or ''))
    if icon:
        fields['icon'] = icon
    quality = _safe(lambda: int(visuals.get('quality')))
    if quality is not None:
        fields['quality'] = quality
    return fields


def _item_fields(s, ctx, name):
    from rewards import card_fields
    from slay_balance import unit
    from slay_zhcn import tr
    fields = dict(kind='unit' if _safe(unit, s, name) else 'tech')
    label = _safe(lambda: tr(s.shop_entry_display_name(name)))
    if label:
        fields['name'] = str(label)
    text = _safe(lambda: tr(s.shop_entry_description(name)))
    if text:
        fields['description'] = str(text)
    cards = _safe(card_fields, s, ctx, name) or {}
    icon = _safe(lambda: str(cards.get('icon') or ''))
    if icon:
        fields['icon'] = icon
    quality = _safe(lambda: int(cards.get('quality')))
    if quality is not None:
        fields['quality'] = quality
    return fields


def _describe(s, ctx, name):
    """Presentation fields for one id; an empty dict falls back to the raw name."""
    try:
        from slay_adventure_gear import split
        prefix, effect = split(name)
    except Exception:
        prefix, effect = '', ''
    try:
        return _gear_fields(s, name, prefix, effect) if prefix else _item_fields(s, ctx, name)
    except Exception:
        return {}


def _record(s, ctx, name, *, kind=None, count=1, source=None, at=None):
    """Queue one real acquisition; a repeated id merges into its first entry."""
    name = str(name or '')
    try:
        count = int(count or 0)
    except (TypeError, ValueError):
        count = 0
    if not name or count <= 0 or not _ready(s, ctx):
        return None
    queue = _queue(ctx)
    for entry in queue:
        if entry.get('id') == name:
            entry['count'] = int(entry.get('count', 1)) + count
            if kind:
                entry['kind'] = kind
            if source and not entry.get('source'):
                entry['source'] = str(source)
            return entry
    entry = dict(id=name, kind='item', name=name, count=count)
    try:
        entry.update(_describe(s, ctx, name))
    except Exception:
        pass
    if kind:
        entry['kind'] = kind
    if source:
        entry['source'] = str(source)
    if at is None or at >= len(queue):
        queue.append(entry)
    else:
        queue.insert(max(0, int(at)), entry)
    return entry


def record(s, ctx, name, *, kind=None, count=1, source=None):
    """Record an acquisition from a grant path that bypasses award/add_gear."""
    return _record(s, ctx, name, kind=kind, count=count,
                   source=source if source is not None else current_source(ctx))


def drain(s, ctx):
    """Return the queued entries and clear them; repeating it yields nothing."""
    queue = getattr(ctx, QUEUE, None)
    if not queue:
        return []
    items = list(queue)
    queue.clear()
    return items


def _purchase_counts(s, ctx, names):
    purchases = s.state(ctx).get('purchases') or {}
    counts = {}
    for name in names:
        try:
            counts[name] = int(purchases.get(name, 0))
        except (TypeError, ValueError):
            counts[name] = 0
    return counts


def _record_award(s, ctx, names, before, start):
    """Queue the direct grants of one award call ahead of its side effects."""
    after = _purchase_counts(s, ctx, names)
    queue = _queue(ctx)
    placed = 0
    label = current_source(ctx)
    for name in dict.fromkeys(names):
        delta = int(after.get(name, 0)) - int(before.get(name, 0))
        if delta <= 0:
            continue
        size = len(queue)
        _record(s, ctx, name, count=delta, source=label, at=start + placed)
        if len(queue) != size:
            placed += 1


def _award(s, ctx, names):
    original = _AWARD
    if original is None:
        return None
    names = list(names)
    start = len(_queue(ctx))
    before = _safe(_purchase_counts, s, ctx, names) if _ready(s, ctx) else None
    result = original(s, ctx, names)
    if before is not None:
        _safe(_record_award, s, ctx, names, before, start)
    return result


def _gear_count(s, ctx, name):
    """Owned copies of one gear id, read straight from the saved gear record."""
    from slay_adventure_gear import POTION, split
    from slay_battle_potions import is_combat
    prefix, effect = split(name)
    if not prefix:
        return 0
    from slay_expedition import records
    data = records(s, ctx).get('gear')
    if not isinstance(data, dict):
        return 0
    values = data.get('relics' if prefix != POTION else ('support' if is_combat(effect) else 'potions'))
    if not isinstance(values, (list, tuple)):
        return 0
    return sum(1 for value in values if value == effect)


def _gear_title(s, name):
    try:
        from slay_adventure_gear import title
        return str(title(s, name))
    except Exception:
        return str(name)


def _add_gear(s, ctx, name, *args, **kwargs):
    original = _ADD_GEAR
    if original is None:
        return None
    if not _ready(s, ctx):
        return original(s, ctx, name, *args, **kwargs)
    stack = _sources(ctx)
    inherited = stack[-1] if stack else None
    # Nested gear (a consumable case filling its slots) inherits this title.
    stack.append(_gear_title(s, name))
    try:
        start = len(_queue(ctx))
        before = _safe(_gear_count, s, ctx, name)
        result = original(s, ctx, name, *args, **kwargs)
        # Consumed relics and salvaged consumables return True without owning it.
        if result and before is not None:
            after = _safe(_gear_count, s, ctx, name)
            if after is not None and after > before:
                _safe(_record, s, ctx, name, source=inherited, at=start)
        return result
    finally:
        stack.pop()


def install(s):
    """Wrap the two grant funnels once, after every other installer ran."""
    if getattr(s, '_acquisitions_installed', False):
        return
    s._acquisitions_installed = True
    import slay_adventure_gear as gear
    import slay_features as features
    global _AWARD, _ADD_GEAR
    if _AWARD is None:
        _AWARD = features.award
    if _ADD_GEAR is None:
        _ADD_GEAR = gear.add_gear
    features.award = _award
    gear.add_gear = _add_gear
