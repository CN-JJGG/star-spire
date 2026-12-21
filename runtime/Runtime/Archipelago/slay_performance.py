"""Reuse read-only calculations within one UI operation, never across saves."""
from contextlib import contextmanager
from functools import lru_cache, wraps


def patch_gui(text):
    """Keep the native mission logic, reusing its expensive hover widgets."""
    if '_slay_mission_widget_cache' in text:
        return text
    old = '        self.mission_buttons = []\n\n        available_missions'
    new = '''        widget_run = (id(self.ctx.slay_config), self.ctx.slay_config.get('run_id')) if slay.enabled(self.ctx) else None
        if widget_run is None or getattr(self, '_slay_widget_run', None) != widget_run:
            self._slay_mission_widget_cache = {}
        self._slay_widget_run = widget_run
        self.mission_buttons = []

        available_missions'''
    if old not in text:
        raise RuntimeError('Mission widget cache patch: native table marker missing')
    text = text.replace(old, new, 1)
    old = '                        mission_button = MissionButton(text=text, size_hint_y=None, height=MISSION_BUTTON_HEIGHT)'
    new = '''                        mission_button = self._slay_mission_widget_cache.get(mission_id) if widget_run else None
                        if mission_button is None:
                            mission_button = MissionButton(text=text, size_hint_y=None, height=MISSION_BUTTON_HEIGHT)
                            mission_button.bind(on_press=self.mission_callback)
                            if widget_run:
                                self._slay_mission_widget_cache[mission_id] = mission_button
                        else:
                            if mission_button.parent:
                                mission_button.parent.remove_widget(mission_button)
                            mission_button.text = text
                        mission_button.is_goal = False
                        mission_button.is_exit = False'''
    if old not in text:
        raise RuntimeError('Mission widget cache patch: native button marker missing')
    text = text.replace(old, new, 1)
    text = text.replace('                        mission_button.bind(on_press=self.mission_callback)\n                        self.mission_buttons.append',
                        '                        self.mission_buttons.append', 1)
    return text


@contextmanager
def read_scope(ctx):
    previous = getattr(ctx, '_slay_read_cache', None)
    if previous is not None:
        yield
        return
    ctx._slay_read_cache = {}
    try:
        yield
    finally:
        ctx._slay_read_cache = None


def invalidate(ctx):
    cache = getattr(ctx, '_slay_read_cache', None)
    if cache is not None:
        cache.clear()


def ui_read(fn):
    @wraps(fn)
    def read(manager, *args, **kwargs):
        with read_scope(manager.ctx):
            return fn(manager, *args, **kwargs)
    return read

def console_read(fn):
    @wraps(fn)
    def read(console,*args,**kwargs):
        with read_scope(console.manager.ctx):return fn(console,*args,**kwargs)
    return read


def module_read(fn):
    @wraps(fn)
    def read(s, ctx, *args, **kwargs):
        with read_scope(ctx):
            return fn(s, ctx, *args, **kwargs)
    return read


@contextmanager
def persist_batch(s, ctx, *, invalidate_on_exit=True, require_save=False):
    """An atomic action writes once, synchronously before returning to the UI."""
    depth = getattr(ctx, '_slay_save_depth', 0)
    ctx._slay_save_depth = depth + 1
    try:
        yield
    except BaseException:
        invalidate_on_exit = True
        if not depth:
            ctx._slay_save_pending = False
        raise
    else:
        if getattr(ctx, '_slay_save_pending', False):
            invalidate_on_exit = True
            if not depth:
                ctx._slay_save_pending = False
                ctx._slay_save_depth = 0
                if s._persist_state(ctx) is False and require_save:
                    raise OSError("Unable to persist journey state")
    finally:
        ctx._slay_save_depth = depth
        if invalidate_on_exit:
            invalidate(ctx)


def batched_action(fn):
    @wraps(fn)
    def action(ctx, *args, **kwargs):
        from worlds.sc2 import slay_the_starcraft as s
        with read_scope(ctx), persist_batch(s, ctx):
            return fn(ctx, *args, **kwargs)
    return action


def install(s):
    if getattr(s, '_performance_installed', False):
        return
    s._performance_installed = True

    # Catalog relationships are immutable for this process; custom tables retain
    # the uncached path so test/mod-specific metadata cannot leak into defaults.
    original_parents = s._unit_specific_parent_names
    cached_parents = lru_cache(maxsize=4096)(lambda name: original_parents(name))

    @wraps(original_parents)
    def parents(name, table=None):
        if table is None or table is s._item_table():
            return cached_parents(name)
        return original_parents(name, table)
    s._unit_specific_parent_names = parents

    original_unlocks = s._owned_unlock_names

    @wraps(original_unlocks)
    def unlocks(ctx, counts=None):
        cache = getattr(ctx, '_slay_read_cache', None)
        if cache is None or counts is not None:
            return original_unlocks(ctx, counts)
        if 'owned_unlocks' not in cache:
            cache['owned_unlocks'] = original_unlocks(ctx)
        return cache['owned_unlocks'].copy()
    s._owned_unlock_names = unlocks

    for name, copy_result in (('nodes', False), ('_logic_owned_item_counts', True)):
        original = getattr(s, name)

        def cached_reader(fn, key, copy_result):
            @wraps(fn)
            def read(ctx):
                cache = getattr(ctx, '_slay_read_cache', None)
                if cache is None:
                    return fn(ctx)
                if key not in cache:
                    cache[key] = fn(ctx)
                result = cache[key]
                return result.copy() if copy_result else result
            return read
        setattr(s, name, cached_reader(original, name, copy_result))

    for name in ('shop_sections', 'shop_render_states', '_roll_shop_stock',
                 'inventory_rows', 'mission_tooltip_section'):
        original = getattr(s, name)

        def scoped_reader(fn):
            @wraps(fn)
            def read(ctx, *args, **kwargs):
                with read_scope(ctx):
                    return fn(ctx, *args, **kwargs)
            return read
        setattr(s, name, scoped_reader(original))

    original_save = s._persist_state

    @wraps(original_save)
    def save(ctx):
        invalidate(ctx)
        if getattr(ctx, '_slay_save_depth', 0):
            ctx._slay_save_pending = True
            return
        return original_save(ctx)
    s._persist_state = save

    original_refresh = s._request_live_item_refresh

    @wraps(original_refresh)
    def refresh(ctx):
        invalidate(ctx)
        return original_refresh(ctx)
    s._request_live_item_refresh = refresh

    original_purchase = s.purchase

    @wraps(original_purchase)
    def purchase(ctx, *args, **kwargs):
        with read_scope(ctx), persist_batch(s, ctx):
            return original_purchase(ctx, *args, **kwargs)
    s.purchase = purchase

def install_final(s):
    """Cache the final feature wrappers too, for the lifetime of one UI read."""
    if getattr(s,'_performance_final_installed',False):return
    s._performance_final_installed=True
    for name in ('nodes','current_frontier','chosen_path'):
        original=getattr(s,name)
        def reader(fn,key):
            @wraps(fn)
            def read(ctx):
                cache=getattr(ctx,'_slay_read_cache',None)
                if cache is None:return fn(ctx)
                token='final:'+key
                if token not in cache:cache[token]=fn(ctx)
                value=cache[token]
                return value.copy() if isinstance(value,list) else value
            return read
        setattr(s,name,reader(original,name))
    original_sections=s.shop_sections
    def sections(ctx,stock=None):
        with read_scope(ctx):
            rows=original_sections(ctx,stock)
            counts=s._logic_owned_item_counts(ctx)
            table=s._item_table()
            from slay_gear_rules import owned_relic
            def exhausted(name):
                if name.startswith('relic::'):return owned_relic(s,ctx,name.split('::',1)[1])
                if name.startswith('potion::') or name in s.POTION_CATALOG:return False
                if name in table:
                    cap=s._shop_cap(ctx,name,table[name])
                    return cap is not None and counts.get(name,0)>=cap
                return s.purchased_count(ctx,name)>0 and not s.can_buy_shop_item(ctx,name)
            return [(category,remaining) for category,names in rows
                    if (remaining:=[n for n in names if not exhausted(n)])]
    s.shop_sections=sections
    for name in ('commit_mission','complete_endless_mission','mission_flags_for_mission'):
        original=getattr(s,name)
        def scoped(fn):
            @wraps(fn)
            def action(ctx,*args,**kwargs):
                with read_scope(ctx):return fn(ctx,*args,**kwargs)
            return action
        setattr(s,name,scoped(original))


def install_late(s):
    """Operation-local caches only; saving still invalidates every computed view."""
    if getattr(s,'_slay_late_perf',False):return
    s._slay_late_perf=True
    import slay_adventure_gear as gear
    import slay_gear_rules as rules
    import time,logging
    old_catalog=gear.available_catalog
    def catalog(ctx,kind,include_initial=False,include_legendary=False,ignore_races=False,include_units=False):
        cache=getattr(ctx,'_slay_read_cache',None)
        key=('final_catalog',kind,include_initial,include_legendary,ignore_races,include_units)
        if cache is None:return old_catalog(ctx,kind,include_initial,include_legendary,ignore_races,include_units)
        if key not in cache:cache[key]=old_catalog(ctx,kind,include_initial,include_legendary,ignore_races,include_units)
        return cache[key].copy()
    gear.available_catalog=catalog
    original=rules.sources
    def sources(module,ctx,mid,include_pending=True,validate=True):
        cache=getattr(ctx,'_slay_read_cache',None)
        key=('final_sources',mid,include_pending,validate)
        if cache is None:return original(module,ctx,mid,include_pending,validate)
        if key not in cache:cache[key]=original(module,ctx,mid,include_pending,validate)
        return [dict(e,effects=list(e['effects']),mechanics=dict(e['mechanics'])) for e in cache[key]]
    rules.sources=sources
    old_nodes=s.nodes
    def nodes(ctx):
        with read_scope(ctx):
            cache=ctx._slay_read_cache
            if 'final_nodes' not in cache:cache['final_nodes']=old_nodes(ctx)
            return cache['final_nodes']
    s.nodes=nodes
    for name in ('shop_stock','shop_candidates','shop_render_states','shop_sections','inventory_rows','can_buy_shop_item'):
        fn=getattr(s,name)
        def scope(fn):
            @wraps(fn)
            def read(ctx,*args,**kwargs):
                started=time.perf_counter()
                try:
                    with read_scope(ctx):return fn(ctx,*args,**kwargs)
                finally:
                    elapsed=time.perf_counter()-started
                    if elapsed>0.25:logging.getLogger('Starcraft2').warning('[Perf] %s took %.3fs',fn.__name__,elapsed)
            return read
        setattr(s,name,scope(fn))
