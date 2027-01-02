"""Paid removal of a unit unlock, retaining technologies and future rewards.

Consumed AP receipts stay in rooms rather than changing the server inventory.
Local unit purchases are removed; technology purchases are never changed.
"""
from collections import Counter
from pathlib import Path

ITEM = 'shop::remove_unit'
LEDGER = 'unit_removal'


def _number(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _ledger(s, ctx):
    return s.state(ctx).get('rooms', {}).get(LEDGER, {})


def _lost_families(s, ctx):
    """Remember actual losses, never infer them from unowned or never-seen units."""
    from slay_balance import associated
    rooms = (getattr(ctx, 'slay_state', None) or {}).get('rooms', {})
    ledger = rooms.get(LEDGER, {})
    lost = set(ledger.get('units', ()))
    if ledger.get('sacrifice'):
        lost.add(ledger['sacrifice'])
    # Older sales and event losses were persisted outside the removal ledger.
    lost.update(row[0] for row in rooms.get('expedition', {}).get('sales', ()) if row)
    for event in rooms.get('events', {}).values():
        if event.get('last_lost_name'):
            lost.add(event['last_lost_name'])
        for option in event.get('options', ()):
            if option.get('lost_name') and option.get('id') == event.get('selected'):
                lost.add(option['lost_name'])
    if not lost:
        return set(), set()
    owned = {n for n, count in s._logic_owned_item_counts(ctx).items() if count > 0}
    current = associated(s, owned)
    return associated(s, lost) - current, current


def orphaned_technology(s, ctx, name, *, alongside=()):
    """Gate future offers only. A shared parent or bundled unlock keeps the tech valid."""
    if not name:
        return False
    from slay_balance import associated, unit
    cache = getattr(ctx, '_slay_read_cache', None)
    if cache is None:
        lost, current = _lost_families(s, ctx)
    else:
        if 'removed_unit_families' not in cache:
            cache['removed_unit_families'] = _lost_families(s, ctx)
        lost, current = cache['removed_unit_families']
    if not lost:
        return False
    parents = s._unit_specific_parent_names(name)
    if lost.isdisjoint(parents) or not current.isdisjoint(parents):
        return False
    # Morph unlocks also have AP parents. Their own acquisition rules still apply.
    return not unit(s, name) and (not alongside or associated(s, alongside).isdisjoint(parents))


def record_loss(s, ctx, name):
    """Track the removed type independently of the number of paid removals."""
    from slay_performance import invalidate
    ledger = s.state(ctx).setdefault('rooms', {}).setdefault(LEDGER, {})
    units = ledger.setdefault('units', {})
    units[name] = _number(units.get(name, 0)) + 1
    invalidate(ctx)


def _active(s, ctx):
    return ctx is not None and s.enabled(ctx) and s.state_ready(ctx)


def price(s, ctx):
    """The service's global price, independent of the selected unit type."""
    if not _active(s, ctx):
        return 500
    if __import__('slay_relic_expansion').owned(s, ctx, 'scissors'):
        return 250
    return 500 + 100 * _number(_ledger(s, ctx).get('count', 0))


def choices(s, ctx):
    """Canonical names of owned inventory unit types; innate units are fixed."""
    if not _active(s, ctx):
        return []
    import slay_balance as balance
    from slay_commanders import recruitment_id, recruit_roster
    roster = recruit_roster(s, recruitment_id(ctx.slay_config))
    from slay_stukov_culture import protected
    innate = balance.innate_for(ctx)
    return sorted((name for name, count in s._logic_owned_item_counts(ctx).items()
                   if count > 0 and name not in innate and not protected(s,ctx,name) and (balance.unit(s, name) or name in roster)),
                  key=lambda name: (s.shop_entry_display_name(name).casefold(), name))


def _records(ctx, inventory=False):
    records = list(getattr(ctx, 'items_received', ()))
    if inventory:
        snapshot = getattr(ctx, 'slay_state', {}).get('inventory_received_snapshot', ())
        if len(snapshot) > len(records):
            return snapshot
    return records


def _receipt(record):
    if isinstance(record, (list, tuple)):
        return tuple(int(value) for value in record[:3])
    return (int(record.item), int(getattr(record, 'location', 0)),
            int(getattr(record, 'player', 0)))


def _key(record):
    return ':'.join(map(str, _receipt(record)))


def _source_rows(s, ctx, inventory=False):
    """Match the existing Standard/Adventure raw inventory source rules."""
    from slay_expedition import enabled as adventure
    expedition = adventure(ctx)
    table = s._item_table()
    names = {data.code: name for name, data in table.items() if data.code is not None}
    replacements = s.state(ctx).get('duplicate_replacements', {})
    for record in _records(ctx, inventory=inventory and not expedition):
        try:
            code, location, _ = _receipt(record)
        except (TypeError, ValueError, AttributeError):
            continue
        if expedition:
            if location != -2:
                continue
        elif inventory and location == -2:
            continue
        elif location != -2 and s._is_credit_replacement_location(ctx, location):
            continue
        name = names.get(code)
        replacement = replacements.get(str(location)) if location != -2 else None
        if replacement in table:
            name = replacement
        if name is not None:
            yield _key(record), name


def _consumed_counts(s, ctx, inventory=False):
    if getattr(ctx, '_slay_unit_removal_filtered', False) and not inventory:
        return Counter()
    consumed = _ledger(s, ctx).get('receipts', {})
    if not consumed:
        return Counter()
    cache = getattr(ctx, '_slay_read_cache', None)
    cache_key = ('unit_removal_consumed', inventory)
    if cache is not None and cache_key in cache:
        return cache[cache_key].copy()
    seen, result = Counter(), Counter()
    for key, name in _source_rows(s, ctx, inventory):
        seen[key] += 1
        if seen[key] <= _number(consumed.get(key, 0)):
            result[name] += 1
    if cache is not None:
        cache[cache_key] = result.copy()
    return result


def _reason(s, ctx, name=None):
    from slay_expedition import lang
    from slay_adventure_shop import rewards_pending
    if not _active(s, ctx):
        return lang('Run state is not ready.', '存档尚未就绪。')
    if rewards_pending(s, ctx):
        return lang('Claim all battle rewards first.', '请先领取完本场战斗奖励。')
    owned = choices(s, ctx)
    if not owned:
        return lang('No unit types can be removed.', '没有可移除的兵种。')
    if name is not None and name not in owned:
        return lang('That unit type is no longer owned.', '当前未拥有该兵种。')
    floor = __import__('slay_mengsk_statecraft').credit_floor(s, ctx)
    if s.credits(ctx) - price(s, ctx) < floor:
        return lang('Not enough credits.', '军费不足。')
    return ''


def consume_unlock(s, ctx, unit_name):
    """Consume receipts within a validated transaction, without the shop's charge or bonuses."""
    from slay_performance import invalidate
    st=s.state(ctx)
    ledger = st.setdefault('rooms', {}).setdefault(LEDGER, {})
    receipts = ledger.setdefault('receipts', {})
    current = Counter(key for key, name in _source_rows(s, ctx) if name == unit_name)
    for key, count in current.items():
        receipts[key] = max(_number(receipts.get(key, 0)), count)
    # Unit purchases are local inventory, unlike the AP server's receipts.
    # Keep every technology entry and the separate purchase-cycle history.
    st.setdefault('purchases', {}).pop(unit_name, None)
    record_loss(s, ctx, unit_name)
    # Other source extensions can provide a unit without an AP receipt.
    # Consume that existing contribution, while allowing later gains.
    residue = _number(s._logic_owned_item_counts(ctx).get(unit_name, 0))
    if residue:
        extra = ledger.setdefault('extra', {})
        extra[unit_name] = _number(extra.get(unit_name, 0)) + residue
    invalidate(ctx)


def remove(s, ctx, unit_name):
    """Remove one whole unit type atomically without using purchase allowance."""
    from slay_expedition import lang, transaction
    from slay_performance import invalidate
    reason = _reason(s, ctx, unit_name)
    if reason:
        return False, reason

    def action():
        # A selector can remain open while another purchase changes the state.
        reason = _reason(s, ctx, unit_name)
        if reason:
            return False, reason
        cost = price(s, ctx)
        st = s.state(ctx)
        consume_unlock(s,ctx,unit_name)
        ledger = st['rooms'][LEDGER]
        ledger['count'] = _number(ledger.get('count', 0)) + 1
        st['spent'] = _number(st.get('spent', 0)) + cost
        if __import__('slay_relic_expansion').owned(s, ctx, 'scrap_receipt'):
            rooms = st.setdefault('rooms', {})
            rooms['credit_bonus'] = _number(rooms.get('credit_bonus', 0)) + 200
            cp_ledger = __import__('slay_checkpoint_cards').ledger(s, ctx)
            cp_ledger['bonus_charges'] = _number(cp_ledger.get('bonus_charges', 0)) + 1
        invalidate(ctx)
        return True, lang('Unit type removed. Technologies retained.', '兵种已移除，相关科技已保留。')

    return transaction(s, ctx, action)


def install(s):
    """Install after unit-source extensions and before final UI read caches."""
    if getattr(s, '_unit_removal_installed', False):
        return
    s._unit_removal_installed = True
    from slay_expedition import lang

    old_counts = s._logic_owned_item_counts
    def counts(ctx):
        result = old_counts(ctx).copy()
        if _active(s, ctx):
            removed = _consumed_counts(s, ctx)
            removed.update({name: _number(value) for name, value in _ledger(s, ctx).get('extra', {}).items()})
            for name, amount in removed.items():
                result[name] = max(0, result.get(name, 0) - amount)
            if ctx.slay_config.get('nightmare'):
                lost=_ledger(s,ctx).get('sacrifice')
                if lost:result.pop(lost,None)
        return result
    s._logic_owned_item_counts = counts

    old_actual = s._actual_item_counts
    def actual(ctx):
        result = old_actual(ctx).copy()
        if _active(s, ctx):
            for name, amount in _consumed_counts(s, ctx, inventory=True).items():
                result[name] = max(0, result.get(name, 0) - amount)
            if ctx.slay_config.get('nightmare'):
                lost=_ledger(s,ctx).get('sacrifice')
                if lost:result.pop(lost,None)
        return result
    s._actual_item_counts = actual

    old_sync = s.sync_duplicate_item_replacements
    def sync(ctx):
        consumed = _ledger(s, ctx).get('receipts', {}) if _active(s, ctx) else {}
        original = getattr(ctx, 'items_received', None)
        if not consumed or original is None:
            return old_sync(ctx)
        # The original duplicate detector scans raw AP receipts directly.
        # Hide consumed occurrences only for that scan, so a later receipt
        # can unlock the unit again instead of becoming a duplicate reward.
        seen, remaining = Counter(), []
        for item in original:
            key = _key(item)
            seen[key] += 1
            if seen[key] > _number(consumed.get(key, 0)):
                remaining.append(item)
        from slay_performance import invalidate
        previous = getattr(ctx, '_slay_unit_removal_filtered', False)
        ctx._slay_unit_removal_filtered = True
        ctx.items_received = remaining
        invalidate(ctx)
        try:
            return old_sync(ctx)
        finally:
            ctx.items_received = original
            ctx._slay_unit_removal_filtered = previous
            invalidate(ctx)
    s.sync_duplicate_item_replacements = sync

    old_augment = s.augment_network_items
    def augment(ctx, items, table):
        old_augment(ctx, items, table)
        if not _active(s, ctx):
            return
        names = _ledger(s, ctx).get('units', {})
        if not names:
            return
        owned = s._logic_owned_item_counts(ctx)
        caps = {table[name].code: _number(owned.get(name, 0)) for name in names
                if name in table and table[name].code is not None}
        seen = Counter()
        kept = []
        for item in items:
            if item.item in caps:
                seen[item.item] += 1
                if seen[item.item] > caps[item.item]:
                    continue
            kept.append(item)
        items[:] = kept
    s.augment_network_items = augment

    old_inventory = s.inventory_rows
    def inventory(ctx):
        rows = old_inventory(ctx)
        names = _ledger(s, ctx).get('units', {}) if _active(s, ctx) else {}
        if not names:
            return rows
        result = []
        for row in rows:
            name = row.get('canonical_name')
            if name in names:
                # The original inventory has a stable AP snapshot for brief
                # network resyncs; its AP count was already filtered above.
                total = _number(row.get('ap_count', 0)) + _number(row.get('shop_count', 0))
                if not total:
                    continue
                row = dict(row)
                shop = min(total, _number(s.state(ctx).get('purchases', {}).get(name, 0)))
                row.update(ap_count=total - shop, shop_count=shop, total=total)
            result.append(row)
        return result
    s.inventory_rows = inventory

    old_price = s.price_for_item
    s.price_for_item = lambda name, ctx=None, **kw: price(s, ctx) if name == ITEM else old_price(name, ctx, **kw)
    old_name, old_desc, old_icon = s.shop_entry_display_name, s.shop_entry_description, s.shop_entry_icon
    s.shop_entry_display_name = lambda name, *a, **kw: lang('Remove unit type', '移除单位') if name == ITEM else old_name(name, *a, **kw)
    description = ('Remove one owned unit type from your inventory. Retain its technologies; acquiring the unit again restores it. Costs 500 credits, +100 after each removal. Does not use a purchase allowance.',
                   '从背包移除一种兵种，保留相关科技。重新获得后可再次使用。售价500军费起，每次移除后增加100军费。不消耗购买次数。')
    s.shop_entry_description = lambda name, *a, **kw: lang(*description) if name == ITEM else old_desc(name, *a, **kw)
    icon = str(Path(__file__).with_name('slay_assets') / 'icons' / 'btn-ability-hornerhan-salvagebonus.png')
    s.shop_entry_icon = lambda name, *a, **kw: icon if name == ITEM else old_icon(name, *a, **kw)
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda name, *a, **kw: lang('Shop', '商店') if name == ITEM else old_category(name, *a, **kw)
    old_can = s.can_buy_shop_item
    s.can_buy_shop_item = lambda ctx, name, *a, **kw: not _reason(s, ctx) if name == ITEM else old_can(ctx, name, *a, **kw)
    old_stock = s.shop_stock
    def stock(ctx):
        result = list(old_stock(ctx))
        if _active(s, ctx) and ITEM not in result:
            result.append(ITEM)
        return result
    s.shop_stock = stock
    old_sections = s.shop_sections
    def sections(ctx, stock=None):
        rows = old_sections(ctx, None if stock is None else [name for name in stock if name != ITEM])
        if not _active(s, ctx):
            return rows
        result = []
        added = False
        for title, names in rows:
            if title in ('Shop', '商店') and not added:
                names = list(names)
                if ITEM not in names:
                    names.append(ITEM)
                added = True
            result.append((title, names))
        if not added:
            result.insert(0, (lang('Shop', '商店'), [ITEM]))
        return result
    s.shop_sections = sections
    old_render = s.shop_render_states
    def render(ctx, names, *a, **kw):
        names = list(names)
        result = old_render(ctx, [name for name in names if name != ITEM], *a, **kw)
        if ITEM in names:
            result[ITEM] = (0, not _reason(s, ctx), price(s, ctx))
        return result
    s.shop_render_states = render
    old_purchase = s.purchase
    def purchase(ctx, name, **kw):
        if name == ITEM:
            return False, _reason(s, ctx) or lang('Choose a unit type to remove.', '请选择要移除的兵种。')
        return old_purchase(ctx, name, **kw)
    s.purchase = purchase
