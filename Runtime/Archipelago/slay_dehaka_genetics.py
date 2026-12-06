"""Primal army loadouts, capped progression and an explicit native upgrade bridge.

Pure functions (new_state, validate_loadout, set_module) also power the local demo.
They never read or write a launcher's save. Context adapters persist via expedition
transactions and freeze the loadout when a mission is committed.
"""
from slay_dehaka_locale import L, F, localized, english
from copy import deepcopy
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
import json
import random

ROOT = Path(__file__).resolve().parent
UNIT_PREFIX = 'dehaka_unit::'
MODULE_PREFIX = 'dehaka_module::'
TRACK = 'Primal Evolution'
PRIMAL_UNITS = 'Primal Units'
ORGAN_SHOP = 'Primal Organs'
GENE_SHOP = 'Primal Genes'
GENE_EXPRESSIONS = ('dominant', 'recessive')
GENE_EXPRESSION_LIMIT = 5
DOMINANT_ONLY_LEADERS = frozenset(('AP_DH_DehakaGlevig', 'AP_DH_DehakaMurvar', 'AP_DH_DehakaDakrun'))
SALVAGE_GENE_CHANCE = 0.20
INTRINSIC_INDICES = (13, 14, 15, 16)
SLOT_ZONES = dict(body='internal', gland='internal', carapace='external', weapon='external', mobility='external', gene='gene')
SLOT_NAMES = dict(body=L('循环器官'), gland=L('腺体'), carapace=L('甲壳'), weapon=L('武器'), mobility=L('运动器官'), gene=L('可塑基因'))


def enabled(ctx):
    cfg = getattr(ctx, 'slay_config', {})
    return cfg.get('game_mode') in ('expedition','adventure') and bool(cfg.get('commander_mode')) and cfg.get('commander_id') == 'dehaka'


@lru_cache(maxsize=1)
def catalog():
    result = json.loads((ROOT / 'slay_dehaka_genetics.json').read_text('utf-8'))
    native_path = ROOT / 'slay_dehaka/catalog.json'
    native = json.loads(native_path.read_text('utf-8')) if native_path.is_file() else {}
    result['loadout_migrations'] = deepcopy(native.get('loadout_migrations', {}))
    SLOT_NAMES.update({key:row['name'] for key,row in result.get('slot_types',{}).items()})
    SLOT_ZONES.update({key:row['zone'] for key,row in result.get('slot_types',{}).items()})
    units = []
    for index, row in enumerate(native.get('units', [])):
        if not (row.get('evolution_target') or row.get('starting_roster')):
            continue
        ident = row.get('catalog_id', row.get('id'))
        profile = result['unit_profiles'].get(ident)
        if profile is None:
            continue
        unit = dict(row, **deepcopy(profile))
        unit.update(id=ident, catalog_id=ident, item=UNIT_PREFIX + ident if row.get('shop_roster') else None,
                    native_index=int(row.get('native_index', index)))
        labels = profile.get('slot_labels', {})
        unit['slots'] = [dict(id=f'{kind}:{n}', type=kind, zone=SLOT_ZONES.get(kind, 'external'),
                              name=labels.get(f'{kind}:{n}', SLOT_NAMES.get(kind, kind)))
                         for n, kind in enumerate(unit['slots'])] + [dict(id='gene:0', type='gene', zone='gene', name=labels.get('gene:0', SLOT_NAMES['gene']))]
        if profile.get('slot_defs'):
            unit['slots']=deepcopy(profile['slot_defs'])
        unit['core'].update(fixed=True, editable=False, zone='core')
        units.append(unit)
    units.sort(key=lambda row: row['native_index'])
    result['units'] = units
    result['modules_by_id'] = {row['id']: row for row in result['modules']}
    for row in result['modules']:
        row['item'] = MODULE_PREFIX + row['id']
    return result


def clear_catalog_cache():
    catalog.cache_clear()
    _display_modules.cache_clear()
    _display_units.cache_clear()
    _module_details.cache_clear()


@lru_cache(maxsize=2)
def _display_modules(language):
    return {key:localized(row) for key,row in module_rows().items()}


def display_modules():
    return _display_modules(english())


@lru_cache(maxsize=2)
def _display_units(language):
    return [localized(row) for row in catalog()['units']]


def display_units():
    return _display_units(english())


def unit_rows():
    return {row['id']: row for row in catalog()['units']}


def dominant_only_genes(unit):
    row = unit_rows().get(unit, {}) if isinstance(unit, str) else unit
    return row.get('kind') == 'building' or row.get('id') in DOMINANT_ONLY_LEADERS


def gene_expressions(unit):
    row = unit_rows().get(unit, {}) if isinstance(unit, str) else unit
    if dominant_only_genes(row):
        return ('dominant',)
    return tuple(row.get('gene_expressions', GENE_EXPRESSIONS))


def gene_expression_error(unit):
    return L('族群首领和原始建筑只能装配显性基因。') if dominant_only_genes(unit) else L('德哈卡只能装配隐性基因。')


def migrate_gene_expression_rules(data):
    """Return invalid restricted equipment to spare inventory without changing ownership.

    Only the supplied mutable army state is edited. Frozen mission snapshots
    are read through gene_entries and never passed here by this module.
    """
    returned = []
    for ident, entries in data.get('gene_loadouts', {}).items():
        if not dominant_only_genes(ident) or not isinstance(entries, list):
            continue
        kept = []
        for index, entry in enumerate(entries):
            if isinstance(entry, dict) and entry.get('expression') == 'recessive':
                returned.append(dict(unit=ident, index=index, entry=deepcopy(entry)))
            else:
                kept.append(entry)
        data['gene_loadouts'][ident] = kept
    if returned:
        data.setdefault('history', []).append(dict(kind='dominant_only_gene_migration', version=4,
                                                  returned=len(returned), entries=returned))
    data['gene_rule_version'] = 4
    return data


def starting_units():
    """Initial army cards exclude factories and defensive structures."""
    return [row for row in catalog()['units'] if row.get('starting_roster') and row.get('kind') != 'building']


def shop_units():
    return [row for row in catalog()['units'] if row.get('shop_roster')]


def module_rows():
    return catalog()['modules_by_id']


def migrate_loadouts(loadouts):
    """Map legacy nest templates to their summoned leaders without editing a save.

    Slot IDs body:0 and carapace:1 deliberately stay stable. A conflicting mixed
    old/new template is rejected instead of discarding either configuration.
    """
    result = deepcopy(loadouts)
    for old, new in catalog().get('loadout_migrations', {}).items():
        if old not in result:
            continue
        merged = result.get(new, {}).copy()
        for slot, module in result[old].items():
            if slot in merged and merged[slot] != module:
                raise ValueError(L('旧巢穴与首领配置冲突：') + new + ' / ' + slot)
            merged[slot] = module
        result[new] = merged
        del result[old]
    units=unit_rows();modules=module_rows()
    for ident,equipped in list(result.items()):
        if ident not in units:continue
        unit=units[ident];slots={slot['id']:slot for slot in unit['slots'] if slot['type']!='gene'}
        kept={};pending=[]
        for slot,mid in equipped.items():
            module=modules.get(mid)
            if module and module['kind']=='gene':kept[slot]=mid
            elif module and slot in slots and compatible(unit,module,slots[slot]):kept[slot]=mid
            else:pending.append(mid)
        for mid in pending:
            module=modules.get(mid)
            if not module:continue
            target=next((slot for slot,row in slots.items() if slot not in kept and compatible(unit,module,row)),None)
            if target is not None:kept[target]=mid
        result[ident]=kept
    return result


def new_state():
    initial = [m['id'] for m in catalog()['modules'] if m.get('starting')]
    return dict(version=4, gene_rule_version=2, initialized=True, unlocked=initial, owned_modules={mid: 1 for mid in initial},
                organ_capacity=catalog()['limits']['starting_organ_capacity'], gene_capacity=0,
                loadouts={u['id']: {} for u in catalog()['units']}, gene_loadouts={u['id']: [] for u in catalog()['units']},
                victory_seen=[], checkpoints={}, gene_offers={}, gene_claimed=[], history=[])

def state(s, ctx):
    from slay_expedition import records
    records_ = records(s, ctx)
    data = records_.get('dehaka_genetics')
    if data is None:
        data = new_state()
        records_['dehaka_genetics'] = data
    if 'owned_modules' not in data:
        equipped = equipped_module_counts(data)
        data['owned_modules'] = {mid: max(1, equipped.get(mid, 0))
                                 for mid in set(data.get('unlocked', ())) | set(equipped)}
        data.setdefault('history', []).append(dict(kind='inventory_migration', version=2))
    if 'gene_loadouts' not in data:
        data['gene_loadouts'] = {u['id']: [] for u in catalog()['units']}
        for ident, slots in data.get('loadouts', {}).items():
            for slot, mid in list(slots.items()):
                if module_rows().get(mid, {}).get('kind') == 'gene':
                    data['gene_loadouts'].setdefault(ident, []).append(dict(module=mid, expression='dominant'))
                    slots.pop(slot)
        data.setdefault('history', []).append(dict(kind='gene_expression_migration', version=3))
    # The removed Viper's actual items return to the bag. Retain its old layout
    # in an archive; frozen missions still keep their own untouched snapshot.
    retired = data.setdefault('retired_loadouts', {})
    for row in catalog()['units']:
        if row.get('active', True):
            continue
        ident = row['id']
        if data.get('loadouts', {}).get(ident) or data['gene_loadouts'].get(ident):
            retired[ident] = dict(organs=deepcopy(data.get('loadouts', {}).get(ident, {})),
                                  genes=deepcopy(data['gene_loadouts'].get(ident, [])))
            data.setdefault('loadouts', {})[ident] = {}
            data['gene_loadouts'][ident] = []
    # Keep the first five entries of each expression in original order.
    # Ownership is unchanged, so removed equipment immediately returns to spare inventory.
    if data.get('gene_rule_version',0)<3:
        returned = 0
        for ident, entries in data['gene_loadouts'].items():
            expression_counts = Counter()
            kept = []
            for entry in entries:
                expression = entry.get('expression') if isinstance(entry, dict) else None
                if expression in GENE_EXPRESSIONS:
                    expression_counts[expression] += 1
                    if expression_counts[expression] > GENE_EXPRESSION_LIMIT:
                        returned += 1
                        continue
                kept.append(entry)
            data['gene_loadouts'][ident] = kept
        if returned:
            data.setdefault('history', []).append(dict(kind='gene_limit_migration', returned=returned, limit=GENE_EXPRESSION_LIMIT))
    if data.get('anatomy_version',0)<2:
        before=deepcopy(data.get('loadouts',{}))
        data['loadouts']=migrate_loadouts(before)
        data.setdefault('history',[]).append(dict(kind='anatomy_migration',previous=before,version=2))
        data['anatomy_version']=2
    hero=next((row['id'] for row in catalog()['units'] if row['native_index']==13),None)
    if hero and data.get('gene_rule_version',0)<3:
        entries=data.get('gene_loadouts',{}).get(hero,[])
        old=deepcopy(entries)
        for entry in entries:entry['expression']='recessive'
        data['gene_loadouts'][hero]=entries[:GENE_EXPRESSION_LIMIT]
        if old!=data['gene_loadouts'][hero]:data.setdefault('history',[]).append(dict(kind='hero_recessive_migration',previous=old))
    data['organ_capacity']=max(int(catalog()['limits']['starting_organ_capacity']),int(data.get('organ_capacity',0)))
    migrate_gene_expression_rules(data)
    data['version'] = 5
    return data

def initialize(s, ctx):
    if not enabled(ctx) or not s.state_ready(ctx):return
    data=state(s,ctx)
    cache=getattr(ctx,'_slay_read_cache',None)
    token=('dehaka_initialized',id(data))
    if cache is not None and cache.get(token):return
    purchases=s.state(ctx).setdefault('purchases',{})
    changed=False
    data.setdefault('loadouts',{})
    if not data.get('starting_roster_version'):
        old_cards=[UNIT_PREFIX+row['id']for row in catalog()['units']if row['native_index']<=13]
        if all(int(purchases.get(n,0))>0 for n in old_cards):
            initial={row['item']for row in starting_units()}
            for n in old_cards:
                if n not in initial:
                    remaining=max(0,int(purchases[n])-1)
                    if remaining:purchases[n]=remaining
                    else:purchases.pop(n,None)
            data.setdefault('history',[]).append(dict(kind='starting_roster_migration',version=2))
        data['starting_roster_version']=2;changed=True
    for row in starting_units():
        if int(purchases.get(row['item'],0))<1:purchases[row['item']]=1;changed=True
    for mid,count in module_counts(data).items():
        if purchases.get(MODULE_PREFIX+mid)!=count:purchases[MODULE_PREFIX+mid]=count;changed=True
    unlocked=sorted(unlocked_unit_ids(s,ctx))
    if data.get('unlocked_units')!=unlocked:data['unlocked_units']=unlocked;changed=True
    if changed:__import__('slay_performance').invalidate(ctx)
    cache=getattr(ctx,'_slay_read_cache',None)
    if cache is not None:cache[token]=True


def _budget(data, kind):
    if kind=='gene':return None
    victories = len(data.get('victory_seen', []))
    rows = catalog()['limits']['unit_' + kind + '_budget']
    return max(value for threshold, value in rows if victories >= threshold)


def compatible(unit, module, slot):
    if slot['type'] not in module['slot_types']:
        return False
    if module.get('unit_ids') and unit['id'] not in module['unit_ids']:
        return False
    if set(module.get('excluded_tags', ())).intersection(unit.get('tags', ())):
        return False
    return set(module.get('requires_tags', ())).issubset(unit.get('tags', ()))


def equipped_module_counts(data, loadouts=None, gene_loadouts=None):
    organs = data.get('loadouts', {}) if loadouts is None else loadouts
    result = Counter(mid for equipped in organs.values() for mid in equipped.values() if mid in module_rows())
    genes = data.get('gene_loadouts', {}) if gene_loadouts is None else gene_loadouts
    for entries in genes.values():
        result.update(entry.get('module') for entry in entries if entry.get('module') in module_rows())
    return dict(result)

def module_counts(data):
    if 'owned_modules' in data:
        return {mid: max(0, int(count)) for mid, count in data['owned_modules'].items() if mid in module_rows()}
    equipped = equipped_module_counts(data)
    return {mid: max(1, equipped.get(mid, 0)) for mid in set(data.get('unlocked', ())) | set(equipped)}


def available_module_count(data, module_id, loadouts=None, exclude_unit=None, exclude_slot=None):
    used = equipped_module_counts(data, loadouts).get(module_id, 0)
    selected = (data.get('loadouts', {}) if loadouts is None else loadouts).get(exclude_unit, {}).get(exclude_slot)
    if selected == module_id:
        used -= 1
    return max(0, module_counts(data).get(module_id, 0) - used)

def validate_loadout(data, loadouts=None, gene_loadouts=None):
    loadouts = data.get('loadouts', {}) if loadouts is None else loadouts
    genes = deepcopy(data.get('gene_loadouts', {})) if gene_loadouts is None else deepcopy(gene_loadouts)
    try:
        loadouts = migrate_loadouts(loadouts)
    except ValueError as exc:
        return False, str(exc)
    modules, units = module_rows(), unit_rows()
    owned = module_counts(data)
    copies = Counter()
    total_organ = 0
    for ident, equipped in loadouts.items():
        if ident not in units:
            return False, L('未知原始单位：') + str(ident)
        unit, used = units[ident], 0
        slots = {slot['id']: slot for slot in unit['slots']}
        for slot_id, mid in equipped.items():
            if slot_id == 'core' or mid == 'core':
                return False, L('核心基因固定，不能改写。')
            if mid not in modules or slot_id not in slots:
                return False, L('未知槽位或模块。')
            module = modules[mid]
            if not compatible(unit, module, slots[slot_id]):
                return False, L('此模块不兼容该兵种或槽位。')
            if module['kind'] == 'gene':
                # Read old frozen/draft shapes without changing their save.
                genes.setdefault(ident, []).append(dict(module=mid, expression='dominant'))
                continue
            copies[mid] += 1
            used += int(module['cost'])
        if used > _budget(data, 'organ'):
            return False, L('器官超出该单位当前预算。')
        total_organ += used
    if total_organ > int(data.get('organ_capacity', 0)):
        return False, L('全军器官容量不足。')
    for ident, entries in genes.items():
        if ident not in units or not isinstance(entries, list):
            return False, L('未知原始单位或基因列表。')
        expression_counts = Counter()
        for entry in entries:
            if not isinstance(entry, dict):
                return False, L('基因条目无效。')
            mid = entry.get('module')
            module = modules.get(mid)
            if module is None or module['kind'] != 'gene' or entry.get('expression') not in GENE_EXPRESSIONS:
                return False, L('基因条目或显隐类型无效。')
            if not compatible(units[ident], module, dict(type='gene')):
                return False, L('该基因不兼容此单位。')
            expression = entry['expression']
            if expression not in gene_expressions(units[ident]):
                return False,gene_expression_error(units[ident])
            expression_counts[expression] += 1
            if expression_counts[expression] > GENE_EXPRESSION_LIMIT:
                label = L('显性') if expression == 'dominant' else L('隐性')
                return False, label + L('基因最多装配5条，核心基因不计入。')
            copies[mid] += 1
    if any(count > owned.get(mid, 0) for mid, count in copies.items()):
        return False, L('背包中的模块数量不足。')
    return True, L('装配有效。')

def set_module(data, unit_id, module_id, slot_id=None):
    """Edit a supplied state in memory. A failed edit leaves it byte-for-byte intact."""
    units = unit_rows()
    if unit_id not in units:
        return False, L('未知原始单位。')
    if not _unit_editable(data, unit_id):
        return False, L('该原始单位尚未解锁。')
    if slot_id == 'core' or module_id == 'core':
        return False, L('核心基因固定，不能改写。')
    try:
        loadouts = migrate_loadouts(data.get('loadouts', {}))
    except ValueError as exc:
        return False, str(exc)
    equipped = loadouts.setdefault(unit_id, {})
    if module_id is not None and module_rows().get(module_id, {}).get('kind') == 'gene':
        return append_gene(data, unit_id, module_id)
    if module_id is None and slot_id == 'gene:0':
        return remove_gene(data, unit_id, 0)
    if module_id is None:
        if slot_id not in {r['id'] for r in units[unit_id]['slots']}:
            return False, L('未知槽位。')
        equipped.pop(slot_id, None)
    else:
        module = module_rows().get(module_id)
        if module is None:
            return False, L('未知模块。')
        if slot_id is None:
            options = [r['id'] for r in units[unit_id]['slots'] if compatible(units[unit_id], module, r)]
            if not options:
                return False, L('此模块不兼容该兵种。')
            slot_id = next((v for v in options if v not in equipped), options[0])
        equipped[slot_id] = module_id
    ok, message = validate_loadout(data, loadouts)
    if ok:
        data['loadouts'] = loadouts
    return ok, message


def equip(s, ctx, unit_id, module_id, slot_id=None):
    if not enabled(ctx) or not s.state_ready(ctx):
        return False, L('德哈卡指挥官未启用。')
    from slay_expedition import transaction
    return transaction(s, ctx, lambda: set_module(state(s, ctx), unit_id, module_id, slot_id))


def unequip(s, ctx, unit_id, slot_id):
    return equip(s, ctx, unit_id, None, slot_id)


def unlock_module(data, module_id, source='shop'):
    if module_id not in module_rows():
        return False, L('未知模块。')
    counts = module_counts(data)
    counts[module_id] = counts.get(module_id, 0) + 1
    data['owned_modules'] = counts
    if module_id not in data.setdefault('unlocked', []):
        data['unlocked'].append(module_id)
    data.setdefault('history', []).append(dict(kind='module', module=module_id, amount=1, source=source))
    return True, L('获得模块 ×1。')


def acquire(s, ctx, module_id, source='shop'):
    if not enabled(ctx) or not s.state_ready(ctx):
        return False, L('德哈卡指挥官未启用。')
    from slay_expedition import transaction
    def action():
        data = state(s, ctx)
        result = unlock_module(data, module_id, source)
        if result[0]:
            s.state(ctx).setdefault('purchases', {})[MODULE_PREFIX + module_id] = module_counts(data)[module_id]
        return result
    return transaction(s, ctx, action)


def unlocked_unit_ids(s, ctx):
    purchases = s.state(ctx).get('purchases', {}) if s.state_ready(ctx) else {}
    return {row['id'] for row in catalog()['units'] if row.get('active',True) and
            (row['native_index'] in INTRINSIC_INDICES or row.get('starting_roster') or
             row.get('item') and int(purchases.get(row['item'],0))>0)}


def _unit_editable(data, unit_id):
    row = unit_rows().get(unit_id)
    if not row or not row.get('active',True):
        return False
    default = {u['id'] for u in catalog()['units'] if u.get('starting_roster') or u['native_index'] in INTRINSIC_INDICES}
    return unit_id in set(data.get('unlocked_units',default))


def gene_entries(data, unit_id):
    entries = deepcopy(data.get('gene_loadouts',{}).get(unit_id,[]))
    if 'gene_loadouts' not in data:
        entries += [dict(module=mid,expression='dominant') for mid in data.get('loadouts',{}).get(unit_id,{}).values()
                    if module_rows().get(mid,{}).get('kind')=='gene']
    # Effective read view also applies current limits to an old frozen mission.
    # The stored list itself is never rewritten here.
    counts = Counter()
    effective = []
    allowed = gene_expressions(unit_id)
    for entry in entries:
        expression = entry.get('expression') if isinstance(entry, dict) else None
        if expression in GENE_EXPRESSIONS and expression not in allowed:
            continue
        if expression in GENE_EXPRESSIONS:
            counts[expression] += 1
            if counts[expression] > GENE_EXPRESSION_LIMIT:
                continue
        effective.append(entry)
    return effective


def set_genes(data, unit_id, entries):
    if not _unit_editable(data,unit_id):
        return False,L('该原始单位尚未解锁。')
    if not isinstance(entries,list):
        return False,L('基因列表无效。')
    candidate = deepcopy(data)
    candidate.setdefault('gene_loadouts',{})[unit_id] = deepcopy(entries)
    ok,message = validate_loadout(candidate)
    if ok:
        data['gene_loadouts'] = candidate['gene_loadouts']
    return ok,message


def append_gene(data, unit_id, module_id, expression=None):
    expression=expression or gene_expressions(unit_id)[0]
    entries=gene_entries(data,unit_id)
    entries.append(dict(module=module_id,expression=expression))
    return set_genes(data,unit_id,entries)


def remove_gene(data, unit_id, index):
    entries=gene_entries(data,unit_id)
    if not isinstance(index,int) or not 0<=index<len(entries):
        return False,L('该基因条目已不存在。')
    entries.pop(index)
    return set_genes(data,unit_id,entries)


def set_gene_expression(data, unit_id, index, expression):
    entries=gene_entries(data,unit_id)
    if not isinstance(index,int) or not 0<=index<len(entries):
        return False,L('该基因条目已不存在。')
    entries[index]['expression']=expression
    return set_genes(data,unit_id,entries)


def gene_entry_effects(entry):
    module=module_rows().get(entry.get('module'),{})
    scale=.5 if entry.get('expression')=='dominant' else 1.
    return {key:value*scale for key,value in module.get('effects',{}).items() if isinstance(value,(int,float))}


def module_cost_delta(module, expression='dominant', legacy_strength=False):
    module=module_rows().get(module,{}) if isinstance(module,str) else module
    quality=max(1,int(module.get('display_quality',1)))
    capacity=max(1,int(module.get('cost',1)))
    values=dict(minerals=5*quality*capacity,gas=5*max(0,quality-2)*capacity)
    if module.get('kind')=='gene':
        if not legacy_strength and expression=='recessive':
            return dict(minerals=0,gas=0)
        half_price = expression=='recessive' if legacy_strength else expression=='dominant'
        if half_price:
            values={key:5*((value+9)//10) for key,value in values.items()}
    return values


def unit_cost_delta(data, unit_id):
    result=dict(minerals=0,gas=0)
    for mid in data.get('loadouts',{}).get(unit_id,{}).values():
        if module_rows().get(mid,{}).get('kind')!='organ':
            continue
        cost=module_cost_delta(mid)
        for key in result:result[key]+=cost[key]
    for entry in gene_entries(data,unit_id):
        cost=module_cost_delta(entry['module'],entry.get('expression','dominant'))
        for key in result:result[key]+=cost[key]
    return result


def _used(data):
    total = dict(organ=0, gene=0)
    for mid, count in equipped_module_counts(data).items():
        row = module_rows().get(mid)
        if row:
            total[row['kind']] += count * int(row['cost'])
    return total

def view(s, ctx):
    initialize(s, ctx)
    data = deepcopy(state(s, ctx))
    data['loadouts'] = migrate_loadouts(data.get('loadouts', {}))
    used = _used(data)
    data['budgets'] = dict(organ=dict(capacity=int(data['organ_capacity']), used=used['organ'],
        available=int(data['organ_capacity'])-used['organ'], per_unit=_budget(data, 'organ')),
        gene=dict(capacity=None, used=used['gene'], available=None, per_unit=None))
    unlocked = unlocked_unit_ids(s, ctx)
    data['unlocked_units'] = sorted(unlocked)
    data['units'] = [dict(row, unlocked=row['id'] in unlocked, equipped=deepcopy(data['loadouts'].get(row['id'], {})),
                          genes=gene_entries(data,row['id']), production_cost=unit_cost_delta(data,row['id']))
                     for row in display_units() if row.get('active',True)]
    copies, equipped = module_counts(data), equipped_module_counts(data)
    data['modules'] = [dict(deepcopy(m), owned=copies.get(m['id'],0), equipped=equipped.get(m['id'],0),
        available=max(0,copies.get(m['id'],0)-equipped.get(m['id'],0))) for m in display_modules().values()]
    data['rules'] = list(catalog().get('rules_en',catalog()['rules']) if english() else catalog()['rules'])
    return data

def sync_battles(s, ctx):
    if not enabled(ctx) or not s.state_ready(ctx):
        return
    initialize(s, ctx)
    from slay_battle_supplies import completed_battles
    data = state(s, ctx)
    changed = False
    for mid in completed_battles(s, ctx):
        if mid in data['victory_seen']:
            continue
        data['victory_seen'].append(mid)
        data['history'].append(dict(kind='victory',mission=mid,gene_reward=True))
        changed = True
    if changed:
        s._persist_state(ctx)


def gene_choices(s, ctx, mid):
    data = state(s, ctx)
    key = str(mid)
    if key not in data['gene_offers']:
        pool = [m['id'] for m in catalog()['modules'] if m['kind'] == 'gene']
        data['gene_offers'][key] = random.Random(f"{ctx.slay_config.get('run_seed')}:dehaka-gene:{mid}").sample(pool, min(3, len(pool)))
        s._persist_state(ctx)
    return [MODULE_PREFIX + module_id for module_id in data['gene_offers'][key] if module_id in module_rows()
            and module_rows()[module_id]['kind'] == 'gene']


def reward_text(reward):
    if isinstance(reward,dict) and reward.get('kind')=='dehaka_gene':return L('基因抽取')
    if isinstance(reward, dict) and reward.get('kind') == 'dehaka_organ':
        amount = int(reward.get('amount', 0))
        pieces = []
        credits = int(reward.get('credits', 0))
        if credits:
            pieces.append(F('+{0}军费', credits))
        if reward.get('module'):
            row = module_rows().get(reward['module'], {})
            pieces.append(localized(row).get('name', reward['module']) + ' ×1')
        elif reward.get('eligible'):
            pieces.append(L('器官抽取'))
        if amount:
            pieces.append(F('器官容量 +{0}', amount))
        return '；'.join(pieces) if pieces else L('本图器官奖励已领取')
    return None


def organ_checkpoint_plan(s, ctx, ordinary):
    """Replace each technology draw and independently preserve the capacity bonus cap."""
    from slay_checkpoint_cards import is_technology,victory_location
    from slay_expedition import records
    ledger=records(s,ctx).get('checkpoints',{})
    result={}
    for key,old in ordinary.items():
        mid,loc=map(int,key.split(':'))
        if key in ledger:
            result[key]=ledger[key]
        elif victory_location(mid,loc):
            result[key]=dict(kind='dehaka_gene')
        elif (isinstance(old,str) and is_technology(s,ctx,old)) or (isinstance(old,dict) and old.get('kind') in ('cards','dehaka_organ')):
            result[key]=dict(kind='dehaka_organ',eligible=True,preview=True,credits=0)
        elif isinstance(old,str):
            result[key]=dict(kind='credits',amount=max(0,int(ctx.slay_config.get('item_credit_reward',50))))
        else:
            result[key]=deepcopy(old)
    return result


def checkpoint(s, ctx, mid, location_ids, plan):
    from slay_expedition import records, transaction
    ledger = records(s, ctx).setdefault('checkpoints', {})
    data = state(s, ctx)
    earned = []
    def action():
        valid = sorted(set(map(int, location_ids)))
        for loc in valid:
            key = f'{int(mid)}:{loc}'
            if key in ledger:continue
            from slay_checkpoint_cards import victory_location,reserve
            if victory_location(mid,loc):
                reserve(s,ctx,mid,loc,within_transaction=True)
                ledger[key]=dict(kind='dehaka_gene')
                earned.append(ledger[key])
                continue
            if key not in plan:continue
            map_key = str(mid)
            reserved = plan[key]
            reward = deepcopy(reserved)
            if isinstance(reserved, dict) and reserved.get('kind') == 'dehaka_organ':
                count = int(data['checkpoints'].get(map_key, 0))
                eligible = bool(reserved.get('eligible', True))
                amount = int(eligible and count < catalog()['limits']['checkpoint_organ_per_map'] and data['organ_capacity'] < catalog()['limits']['organ_capacity_cap'])
                data['checkpoints'][map_key] = count + int(eligible)
                data['organ_capacity'] += amount
                if amount > 0 and __import__('slay_relic_expansion').owned(s, ctx, 'thick_scale'):
                    rooms_ts = s.state(ctx).setdefault('rooms', {})
                    rooms_ts['credit_bonus'] = int(rooms_ts.get('credit_bonus', 0)) + 45 * amount
                module_id = None
                if eligible:
                    from slay_checkpoint_cards import reserve
                    reserve(s,ctx,mid,loc,within_transaction=True)
                reward = dict(kind='dehaka_organ', amount=amount, module=module_id,
                              credits=int(reserved.get('credits', 0)), eligible=eligible)
            credit_amount = int(reward.get('credits', 0)) if isinstance(reward, dict) and reward.get('kind') == 'dehaka_organ' else int(reward.get('amount', 0)) if isinstance(reward, dict) and reward.get('kind') == 'credits' else 0
            if credit_amount:
                rooms = s.state(ctx).setdefault('rooms', {})
                rooms['credit_bonus'] = int(rooms.get('credit_bonus', 0)) + credit_amount
            ledger[key] = reward
            earned.append(reward)
            data['history'].append(dict(kind='checkpoint', key=key, reward=deepcopy(reward)))
        return earned
    result = transaction(s, ctx, action)
    for reward in result:
        text = L('检查点完成；') + (reward_text(reward) or __import__('slay_expedition').checkpoint_reward_text(s, reward))
        s._chat(ctx, text)
        announcements = getattr(ctx, 'announcements', None)
        if announcements is not None:
            announcements.put(text)
    return result


def frozen(s, ctx, mid):
    from slay_gear_rules import mission_snapshot
    snapshot = mission_snapshot(s, ctx, mid)
    if snapshot is not None and 'dehaka_genetics' in snapshot:
        return snapshot['dehaka_genetics']
    initialize(s, ctx)
    data = state(s, ctx)
    purchases = s.state(ctx).get('purchases', {})
    owned_mask = sum(1 << row['native_index'] for row in shop_units() if int(purchases.get(row['item'], 0)) > 0)
    result = dict(enabled=int(enabled(ctx)), version=7, owned_units=owned_mask, loadouts=migrate_loadouts(data['loadouts']),
                  gene_loadouts=deepcopy(data.get('gene_loadouts',{})), skills=__import__('slay_dehaka_shop').counts(s,ctx))
    if snapshot is not None:
        snapshot['dehaka_genetics'] = result
    return result


def _native_profile_command_v6(data, unit, loadouts):
    counts = Counter(loadouts.get(unit['id'], {}).values())
    packed = [0, 0]
    for module_id, count in counts.items():
        module = module_rows().get(module_id)
        if not module or module['kind'] != 'organ':
            continue
        index = int(module['native_index'])
        if 0 <= index < 12:
            packed[index // 6] |= min(9, max(0, int(count))) << (4 * (index % 6))
    genes = Counter((entry['module'], entry['expression']) for entry in gene_entries(data, unit['id']))
    expression_masks = []
    for expression in GENE_EXPRESSIONS:
        mask = 0
        for module in catalog()['modules']:
            index = int(module['native_index'])
            if module['kind'] == 'gene' and 5 <= index <= 7:
                mask |= min(5, genes[(module['id'], expression)]) << (4 * (index - 5))
        expression_masks.append(mask)
    cost = unit_cost_delta(data, unit['id'])
    return (f"?SlayDehakaProfile {unit['native_index']} {packed[0]} {packed[1]} "
            f"{expression_masks[0]} {expression_masks[1]} {cost['minerals']} {cost['gas']}")


def _pack_indices(indices,words):
    if len(indices)>words*3:raise ValueError(L('模块装配超过协议容量。'))
    result=[0]*words
    for n,index in enumerate(indices):
        if not 0<=index<254:raise ValueError(L('模块编号超出协议范围。'))
        result[n//3]|=(index+1)<<(8*(n%3))
    return result

def _native_profile_command(data,unit,loadouts):
    modules=module_rows()
    organs=[int(modules[mid]['native_index']) for mid in loadouts.get(unit['id'],{}).values() if mid in modules and modules[mid]['kind']=='organ']
    packed=_pack_indices(organs,11)
    for expression in GENE_EXPRESSIONS:
        packed+=_pack_indices([int(modules[entry['module']]['native_index']) for entry in gene_entries(data,unit['id']) if entry['expression']==expression],2)
    cost=unit_cost_delta(data,unit['id'])
    return '?SlayDehakaProfile7 '+str(unit['native_index'])+' '+' '.join(map(str,packed+[cost['minerals'],cost['gas']]))

STAT_KEYS=('life_percent','damage_percent','attack_speed_percent','move_percent','armor','life_regen','range','sight','damage_reduction_percent')

def module_effects(module,unit):
    selected=module.get('context_effects',{}).get(unit.get('organ_context','ground'),module.get('effects',{}))
    result={key:value for key,value in selected.items() if key in STAT_KEYS}
    result.update({key:value for key,value in module.get('unit_effects',{}).get(unit['id'],{}).items() if key in STAT_KEYS})
    return result

def effective_bonuses(data,unit_id,active_recessive=()):
    unit=unit_rows()[unit_id];modules=module_rows();raw={key:[0.,0.,0.] for key in STAT_KEYS}
    selected=[(modules[mid],1.) for mid in data.get('loadouts',{}).get(unit_id,{}).values() if mid in modules and modules[mid]['kind']=='organ']
    active=set(active_recessive)
    for n,entry in enumerate(gene_entries(data,unit_id)):
        if entry['expression']=='dominant':selected.append((modules[entry['module']],.5))
        elif n in active:selected.append((modules[entry['module']],1.))
    for module,strength in selected:
        for key,value in module_effects(module,unit).items():
            contribution=value*strength
            raw[key][0 if contribution>0 else 1]+=contribution
            raw[key][2]=max(raw[key][2],contribution)
    knees=catalog()['stacking_rule']['knees'];result={}
    for key,(positive,negative,largest) in raw.items():
        knee=float(knees[key]);rest=positive-largest;effective=largest+rest*knee/(knee+rest)+negative
        if positive or negative:result[key]=dict(raw=positive+negative,effective=round(effective,3),positive=positive,negative=negative)
    return result

def bonus_description(data,unit_id,active_recessive=()):
    names=dict(life_percent=L('生命'),damage_percent=L('伤害'),attack_speed_percent=L('攻速'),move_percent=L('移速'),armor=L('护甲'),life_regen=L('每秒回复'),range=L('射程'),sight=L('视野'),damage_reduction_percent=L('减伤'))
    return ' · '.join(names[key]+f" {row['effective']:+g}"+('%' if key.endswith('_percent') else '') for key,row in effective_bonuses(data,unit_id,active_recessive).items()) or L('无额外属性加成')

@lru_cache(maxsize=320)
def _module_details(module_id, language):
    """Display restrictions without changing canonical compatibility rules."""
    module=module_rows()[module_id]
    if module.get('kind')!='organ':return ''
    separator=', ' if english() else '、'
    unit_ids=module.get('unit_ids',[])
    if unit_ids:
        units={u['id']:u for u in display_units()}
        hosts=separator.join(units[uid].get('name_en',units[uid]['name']) if english() else units[uid].get('name_zh',units[uid]['name']) for uid in unit_ids if uid in units)
    else:
        hosts=L('通用')
        qualifiers=dict(melee=L('近战单位'),ranged=L('远程单位'),air=L('空中单位'),ground=L('地面单位'),structure=L('建筑'))
        restrictions=[qualifiers[tag]for tag in module.get('requires_tags',[])if tag in qualifiers]
        if 'structure'in module.get('excluded_tags',[]):restrictions.append(L('战斗单位'))
        if restrictions:hosts+=' ('+separator.join(restrictions)+')' if english() else '（'+separator.join(restrictions)+'）'
    slots=separator.join(localized(catalog()['slot_types'][kind])['name']for kind in module.get('slot_types',[]))
    return F('适配单位：{0}',hosts or L('通用'))+'\n'+F('槽位：{0}',slots)

def module_details(module):
    return _module_details(module['id'],english())

def module_description(module):
    row=display_modules().get(module['id'],module)
    details=module_details(row)
    return row['description']+('\n'+details if details else '')


def module_offer_stamp(s,ctx):
    return str(s.victory_count(ctx))+':'+str(int(s.state(ctx).get('shop_reroll_nonce',0)))

def _shop_ledger(s,ctx,key):
    # Rooms are preserved by the shared save sanitizer; unregistered root
    # fields are discarded on every transaction. Migrate an in-memory ledger.
    st=s.state(ctx)
    rooms=st.setdefault('rooms',{})
    if key not in rooms and isinstance(st.get(key),dict):
        rooms[key]=deepcopy(st[key])
    return rooms.setdefault(key,{})

def fixed_shop_offers(s,ctx,key,draw):
    """Keep each specialty offer fixed until an actual refresh or victory."""
    stamp=module_offer_stamp(s,ctx)
    ledger=_shop_ledger(s,ctx,'dehaka_shop_stock')
    if ledger.get('stamp')!=stamp:
        ledger.clear();ledger.update(stamp=stamp,offers={})
    offers=ledger.setdefault('offers',{})
    if key not in offers:offers[key]=list(draw())
    return list(offers[key])


def module_offer_purchased(s,ctx,name):
    ledger=_shop_ledger(s,ctx,'dehaka_module_shop_offer')
    if ledger.get('stamp')==module_offer_stamp(s,ctx):return name in ledger.get('taken',())
    if not ledger:return s._shop_cycle_purchase_count(ctx,name)>0
    return False

def mark_module_offer(s,ctx,name):
    st=s.state(ctx);stamp=module_offer_stamp(s,ctx)
    ledger=_shop_ledger(s,ctx,'dehaka_module_shop_offer')
    if ledger.get('stamp')!=stamp:ledger.clear();ledger.update(stamp=stamp,taken=[])
    if name not in ledger['taken']:ledger['taken'].append(name)


def native_commands(s, ctx, mid):
    if not enabled(ctx):return ['?SlayDehaka 0']
    data=frozen(s,ctx,mid)
    loadouts=migrate_loadouts(data['loadouts'])
    version=int(data.get('version',2))
    owned=int(data.get('owned_units',8191))
    if version<5:
        # The three nests were intrinsically open in these frozen missions.
        owned |= (1<<17)|(1<<18)|(1<<19)
    commands=['?SlayDehakaUnits '+str(owned)]
    if version>=7:
        commands.extend(_native_profile_command(data,unit,loadouts) for unit in catalog()['units'])
    elif version>=5:
        commands.extend(_native_profile_command_v6(data,unit,loadouts) for unit in catalog()['units'])
    else:
        # Frozen pre-list missions keep their exact legacy masks and count overrides.
        for unit in catalog()['units']:
            masks=dict(organ=0,gene=0)
            for module_id in loadouts.get(unit['id'],{}).values():
                module=module_rows().get(module_id)
                if module:
                    masks[module['kind']] |= 1<<module['native_index']
            commands.append(f"?SlayDehakaLoadout {unit['native_index']} {masks['organ']} {masks['gene']}")
        for unit in catalog()['units']:
            counts=Counter(loadouts.get(unit['id'],{}).values())
            for module_id,count in sorted(counts.items(),key=lambda entry:module_rows().get(entry[0],{}).get('native_index',-1)):
                module=module_rows().get(module_id)
                if module and count>1:
                    commands.append(f"?SlayDehakaModuleCount {unit['native_index']} {module['native_index']} {count}")
    if version>=7:commands.append('?SlayDehakaSkills '+str(__import__('slay_dehaka_shop').packed_counts(data.get('skills',{}))))
    commands.append('?SlayDehaka '+str(int(data['enabled'])))
    return commands

def ordinary_zerg_unit(s,name):
    if name.startswith((UNIT_PREFIX,MODULE_PREFIX)):
        return False
    item=s._item_table().get(name)
    if item is None or str(getattr(item.race,'name','')).lower()!='zerg':
        return False
    return __import__('slay_balance').unit(s,name)


def salvage_choices(s,ctx):
    if not enabled(ctx) or not s.state_ready(ctx):return []
    return sorted((n for n,count in s._logic_owned_item_counts(ctx).items() if count>0 and ordinary_zerg_unit(s,n)),
                  key=lambda n:(s.shop_entry_display_name(n),n))


def salvage_reward(seed,serial,unit_name):
    rng=random.Random(f"{seed}:dehaka-salvage-v1:{serial}:{unit_name}")
    organs=sorted(m['id'] for m in catalog()['modules'] if m['kind']=='organ')
    genes=sorted(m['id'] for m in catalog()['modules'] if m['kind']=='gene')
    organ=rng.choice(organs)
    gene=rng.choice(genes) if rng.random()<SALVAGE_GENE_CHANCE and genes else None
    chosen=[organ]+([gene] if gene else [])
    return dict(organ=organ,gene=gene,items=[dict(id=mid,name=module_rows()[mid]['name'],kind=module_rows()[mid]['kind'],amount=1) for mid in chosen])


def salvage(s,ctx,unit_name):
    if not enabled(ctx) or not s.state_ready(ctx):
        return False,L('德哈卡指挥官未启用。'),{}
    if getattr(ctx,'slay_game_active',False):
        return False,L('请在关卡外分解单位。'),{}
    if unit_name not in salvage_choices(s,ctx):
        return False,L('当前没有可分解的该异虫单位。'),{}
    from slay_expedition import transaction
    from slay_performance import invalidate
    import slay_unit_removal as removal
    def action():
        if unit_name not in salvage_choices(s,ctx):return False,L('当前未拥有该单位。'),{}
        st=s.state(ctx);data=state(s,ctx)
        ledger=st.setdefault('rooms',{}).setdefault(removal.LEDGER,{})
        purchases=st.setdefault('purchases',{})
        local=max(0,int(purchases.get(unit_name,0)))
        if local:
            if local==1:purchases.pop(unit_name,None)
            else:purchases[unit_name]=local-1
        else:
            receipts=ledger.setdefault('receipts',{})
            seen=Counter();consumed=False
            for key,name in removal._source_rows(s,ctx):
                if name!=unit_name:continue
                seen[key]+=1
                if seen[key]>int(receipts.get(key,0)):
                    receipts[key]=int(receipts.get(key,0))+1;consumed=True;break
            if not consumed:
                extra=ledger.setdefault('extra',{})
                extra[unit_name]=int(extra.get(unit_name,0))+1
        ledger.setdefault('units',{})[unit_name]=int(ledger.get('units',{}).get(unit_name,0))+1
        serial=int(data.get('salvage_serial',0))+1
        reward=salvage_reward(ctx.slay_config.get('run_seed'),serial,unit_name)
        for row in reward['items']:
            unlock_module(data,row['id'],'salvage:'+str(serial))
            purchases[MODULE_PREFIX+row['id']]=module_counts(data)[row['id']]
        data['salvage_serial']=serial
        data.setdefault('history',[]).append(dict(kind='salvage',serial=serial,unit=unit_name,reward=deepcopy(reward)))
        invalidate(ctx)
        names=(', ' if english() else '、').join(localized(module_rows()[row['id']])['name']+' ×1' for row in reward['items'])
        return True,L('分解获得：')+names,reward
    return transaction(s,ctx,action)


def _allowed_ordinary(s, name):
    if s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name) or name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS:
        return True
    item=s._item_table().get(name)
    if item is not None:
        return str(getattr(item.race,'name','')).lower() in ('zerg','any')
    if name.startswith(('bundle:','progression::')) or name in (
        s.KERRIGAN_UNLOCK,s.SPEAR_UNLOCK,s.NOVA_UNLOCK,s.TERRAN_CONTRACTS,s.ZERG_CONTRACTS,s.PROTOSS_CONTRACTS):
        return False
    return s.shop_category_for_item(name) not in ('Terran Units','Terran Upgrades','Protoss Units','Protoss Upgrades','Mercenaries')


def allowed_for_config(s, cfg, name):
    if cfg.get('game_mode') not in ('expedition','adventure') or not cfg.get('commander_mode') or cfg.get('commander_id')!='dehaka':
        return True
    if name.startswith(UNIT_PREFIX):
        return name[len(UNIT_PREFIX):] in {row['id'] for row in shop_units()}
    if name.startswith(MODULE_PREFIX):
        return name[len(MODULE_PREFIX):] in module_rows()
    return _allowed_ordinary(s,name)


def shop_allowed(s, cfg, name):
    if not allowed_for_config(s,cfg,name):
        return False
    if cfg.get('game_mode') not in ('expedition','adventure') or not cfg.get('commander_mode') or cfg.get('commander_id')!='dehaka':
        return True
    if cfg.get('developer_mode') or name.startswith((UNIT_PREFIX,MODULE_PREFIX)):
        return True
    if s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name) or name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS:
        return True
    if name in s._item_table():
        return ordinary_zerg_unit(s,name)
    return s.shop_category_for_item(name) not in ('Terran Upgrades','Zerg Upgrades','Protoss Upgrades','General Upgrades')


@contextmanager
def external_reward_scope(ctx):
    previous=getattr(ctx,'_dehaka_external_reward_scope',False)
    ctx._dehaka_external_reward_scope=True
    try:
        yield
    finally:
        ctx._dehaka_external_reward_scope=previous


def install(s):
    if getattr(s, '_dehaka_genetics_installed', False):
        return
    s._dehaka_genetics_installed = True
    from slay_expedition import lang
    # Register authored names for composed shop cards, history and tooltips.
    __import__('slay_zhcn').register_translations({
        **{m['name_en']: m['name'] for m in catalog()['modules']},
        'Primal Evolution': '原始进化',
        PRIMAL_UNITS: '原始单位', GENE_SHOP: '原始基因', ORGAN_SHOP: '原始器官'})
    import slay_expedition as expedition
    import slay_battle_supplies as supplies
    import slay_gear_rules as gear_rules
    from worlds.sc2.item import ItemData, ZergItemType
    from worlds.sc2.mission_tables import SC2Race
    rows = {u['item']: u for u in shop_units()}
    modules = {m['item']: m for m in catalog()['modules']}
    table = dict(s._item_table())
    for name in rows:
        table[name] = ItemData(None, ZergItemType.Unit, -1, SC2Race.ZERG, quantity=1)
    for name in modules:
        table[name] = ItemData(None, ZergItemType.Mutation_1, -1, SC2Race.ZERG, quantity=0)
    @lru_cache(maxsize=1)
    def item_table():
        # Include wrappers added after this installer, via its current snapshot.
        return table
    s._item_table = item_table
    old_name, old_desc, old_icon = s.shop_entry_display_name, s.shop_entry_description, s.shop_entry_icon
    def name(n):
        if n in modules:
            return lang(modules[n]['name_en'], modules[n]['name'])
        if n in rows:
            return lang(rows[n].get('name_en',rows[n].get('name', rows[n]['id'])), rows[n].get('name_zh', rows[n]['id']))
        return old_name(n)
    def description(n):
        if n in modules:
            row=display_modules()[modules[n]['id']];cost=module_cost_delta(row)
            price=F('生产加价：{0}晶体矿、{1}高能瓦斯。', cost['minerals'], cost['gas'])
            return module_description(row)+'\n'+(L('隐性不增加生产价格。') if row['kind']=='gene' else L('占用')+str(row['cost'])+L('点器官容量。'))+'\n'+price
        if n in rows:return localized(rows[n])['core']['description']
        return old_desc(n)
    def icon(n):
        if n in modules:
            candidate = ROOT / 'slay_assets/icons' / modules[n]['icon']
            return str(candidate if candidate.is_file() else ROOT / 'slay_assets/icons/btn-unit-zerg-zergling.png')
        if n in rows:
            ui_icon = ROOT / rows[n].get('ui_icon', '')
            if ui_icon.is_file():
                return str(ui_icon)
            candidate = ROOT / str(rows[n].get('icon', ''))
            return str(candidate) if candidate.is_file() else old_icon('Primal Zergling')
        return old_icon(n)
    s.shop_entry_display_name, s.shop_entry_description, s.shop_entry_icon = name, description, icon
    old_category = s.shop_category_for_item
    s.shop_category_for_item = lambda n, *a, **kw: (GENE_SHOP if modules[n]['kind']=='gene' else ORGAN_SHOP) if n in modules else PRIMAL_UNITS if n in rows else old_category(n,*a,**kw)
    for track in (PRIMAL_UNITS,GENE_SHOP,ORGAN_SHOP):
        if track not in s.SHOP_CATEGORY_ORDER:
            s.SHOP_CATEGORY_ORDER=tuple(s.SHOP_CATEGORY_ORDER)+(track,)
    old_price = s._price_for_item_before_track_discount
    def base_price(n, c=None):
        if n in modules:
            # Former free blueprint samples must not become infinite free items.
            return int(modules[n]['price'])
        if n in rows:
            source = rows[n].get('price_source')
            usual = old_price(source, None) if source and source in table else int(rows[n].get('base_price', 150))
            total = 3 * int(usual)
            if c is not None and __import__('slay_relic_expansion').owned(s, c, 'thick_scale'):
                total = max(1, int(round(total * 0.8)))
            return total
        return old_price(n, c)
    s._price_for_item_before_track_discount = base_price
    old_can = s.can_buy_shop_item
    def can(ctx, n, *args, **kwargs):
        if n in modules or n in rows:
            from slay_adventure_shop import remaining
            building=getattr(ctx,'_slay_building_stock',False)
            if not enabled(ctx) or not s.state_ready(ctx):return False
            if not building and not __import__('slay_developer_mode').enabled(ctx) and remaining(s,ctx)<=0:return False
            initialize(s,ctx)
            if n in modules:return building or not module_offer_purchased(s,ctx,n)
            return int(s.state(ctx).get('purchases',{}).get(n,0))==0
        if enabled(ctx) and not (allowed_for_config(s,ctx.slay_config,n) if getattr(ctx,'_dehaka_external_reward_scope',False) else shop_allowed(s,ctx.slay_config,n)):
            return False
        return old_can(ctx, n, *args, **kwargs)
    s.can_buy_shop_item = can
    old_eligible = s._eligible_to_buy
    s._eligible_to_buy = lambda c, n: can(c, n) if n in modules or n in rows else (not enabled(c) or (allowed_for_config(s,c.slay_config,n) if getattr(c,'_dehaka_external_reward_scope',False) else shop_allowed(s,c.slay_config,n))) and old_eligible(c,n)
    old_candidates, old_stock = s.shop_candidates, s.shop_stock
    def candidates(ctx, *args, **kwargs):
        result = list(old_candidates(ctx, *args, **kwargs))
        if enabled(ctx):
            result = [n for n in result if shop_allowed(s,ctx.slay_config,n)]
            result.extend(n for n in [*rows, *modules] if n not in result and can(ctx, n))
        return result
    def stock(ctx):
        result=list(old_stock(ctx))
        if enabled(ctx):
            result=[n for n in result if shop_allowed(s,ctx.slay_config,n)]
            from slay_shop_stock import sample,stock_scope
            with stock_scope(ctx):
                nonce=s.state(ctx).get('shop_reroll_nonce',0)
                def draw():
                    rng=random.Random(f"{ctx.slay_config.get('run_seed')}:dehaka-stock-v3:{s.victory_count(ctx)}:{nonce}")
                    units=sample(rng,[n for n in rows if can(ctx,n)],1)
                    organ_slots=6 if __import__('slay_relic_expansion').owned(s,ctx,'blank_blueprint') else 5
                    organs=sample(rng,[n for n,row in modules.items() if row['kind']=='organ' and can(ctx,n)],organ_slots)
                    genes=sample(rng,[n for n,row in modules.items() if row['kind']=='gene' and can(ctx,n)],5)
                    return units+genes+organs
                offers=fixed_shop_offers(s,ctx,'army',draw)
                result=[n for n in result if n not in rows and n not in modules]+[n for n in offers if n in modules or n in rows]
        return result
    s.shop_candidates, s.shop_stock = candidates, stock
    old_purchase = s.purchase
    def purchase(ctx, n, **kwargs):
        if n not in modules and n not in rows:
            return old_purchase(ctx, n, **kwargs)
        if not can(ctx, n):
            return False, L('该兵种已拥有、购买次数不足，或德哈卡未启用。')
        from slay_adventure_shop import remaining, economy
        if not __import__('slay_developer_mode').enabled(ctx) and remaining(s, ctx) <= 0:
            return False, L('请先推进航线，再购买军需品。')
        price = int(s.price_for_item(n, ctx))
        if __import__("slay_mengsk_statecraft").spending_power(s, ctx) < price:
            return False, F('需要 {0} 军费。', price)
        from slay_expedition import transaction
        def action():
            if not can(ctx,n):return False,L('本轮已购买该商品，请刷新商店后再购买。')
            st = s.state(ctx)
            if n in modules:
                ok, message = unlock_module(state(s, ctx), modules[n]['id'])
                if not ok:
                    return ok, message
                st.setdefault('purchases', {})[n] = module_counts(state(s, ctx))[modules[n]['id']]
                mark_module_offer(s,ctx,n)
            else:
                st.setdefault('purchases', {})[n] = 1
                state(s,ctx)['unlocked_units']=sorted(unlocked_unit_ids(s,ctx))
                from slay_overmind import unit_drops
                unit_drops(s,ctx,[n])
            st['spent'] = int(st.get('spent', 0)) + price
            cycle = st.setdefault('shop_cycle_purchases', {})
            cycle[n] = int(cycle.get(n, 0)) + 1
            allowance = economy(s, ctx)
            allowance['bought'] = int(allowance.get('bought', 0)) + 1
            return True, (L('获得：') if n in modules else L('已解锁：')) + name(n) + (' ×1' if n in modules else '')
        return transaction(s, ctx, action)
    s.purchase = purchase
    old_render = s.shop_render_states
    def render(ctx, names, *args, **kwargs):
        result = old_render(ctx, names, *args, **kwargs)
        if enabled(ctx):
            for n in names:
                if n in rows or n in modules:
                    quantity = module_counts(state(s, ctx)).get(modules[n]['id'], 0) if n in modules else int(s.state(ctx).get('purchases', {}).get(n, 0))
                    result[n] = (quantity, can(ctx, n), int(s.price_for_item(n, ctx)))
        return result
    s.shop_render_states = render
    old_inventory = s.inventory_rows
    def inventory(ctx):
        result = old_inventory(ctx)
        if not enabled(ctx):
            return result
        initialize(s, ctx)
        present = {r.get('canonical_name') for r in result}
        data = state(s, ctx)
        local_counts = {n: int(s.state(ctx).get('purchases', {}).get(n, 0)) for n in rows}
        local_counts.update({MODULE_PREFIX + mid: count for mid, count in module_counts(data).items()})
        result = [row for row in result if row.get('canonical_name') not in local_counts or local_counts[row['canonical_name']] > 0]
        for n, count in local_counts.items():
            if count <= 0:
                continue
            if n in present:
                continue
            result.append(dict(id=n, canonical_name=n, name=name(n), description=description(n), icon=icon(n), count=count,
                               ap_count=0, shop_count=count, total=count,
                               race='Zerg', category='Unit Unlocks' if n in rows else 'Upgrades & Abilities',
                               section=PRIMAL_UNITS if n in rows else (GENE_SHOP if modules[n]['kind']=='gene' else ORGAN_SHOP), type='Unit' if n in rows else 'Mutation'))
        for row in result:
            n = row.get('canonical_name')
            if n in rows or n in modules:
                row.update(name=name(n), description=description(n), icon=icon(n), count=local_counts[n],
                           shop_count=local_counts[n], total=local_counts[n])
        return result
    s.inventory_rows = inventory
    import slay_unit_removal as removal
    old_removal_choices = removal.choices
    removal.choices = lambda module, ctx: [n for n in old_removal_choices(module, ctx) if not n.startswith(UNIT_PREFIX)]
    old_sellable = expedition.sellable
    expedition.sellable = lambda module, ctx: [n for n in old_sellable(module, ctx) if not n.startswith((UNIT_PREFIX, MODULE_PREFIX))]
    old_reward_pool = expedition.reward_pool
    def reward_pool(module,ctx):
        if not enabled(ctx):return old_reward_pool(module,ctx)
        from slay_shop_stock import stock_scope
        with external_reward_scope(ctx),stock_scope(ctx):
            ordinary=list(old_reward_pool(module,ctx))
        return list(dict.fromkeys(ordinary+[n for n,row in modules.items() if row['kind']=='gene']))
    expedition.reward_pool=reward_pool
    import slay_features as features
    old_award=features.award
    def award(module,ctx,names):
        names=list(names)
        if enabled(ctx):
            for n in names:
                if n in modules:unlock_module(state(module,ctx),modules[n]['id'],'reward')
        result=old_award(module,ctx,names)
        if enabled(ctx):
            for n in names:
                if n in modules:
                    module.state(ctx).setdefault('purchases',{})[n]=module_counts(state(module,ctx))[modules[n]['id']]
        return result
    features.award=award
    import slay_events as events
    old_encounter,old_option_available=events.encounter,events.option_available
    def encounter(ctx,mid,preview=False):
        if not enabled(ctx):return old_encounter(ctx,mid,preview=preview)
        from slay_shop_stock import stock_scope
        with external_reward_scope(ctx),stock_scope(ctx):
            record=old_encounter(ctx,mid,preview=preview)
        if not record or record.get('selected') or record.get('dehaka_reward_version')==3:
            return record
        # Restore still-unclaimed unit/technology choices from the older
        # forced-gene adapter. Completed event history is never rewritten.
        if record.get('dehaka_reward_version')==2:
            definition=events.EVENTS.get(record.get('event_id'),{})
            originals={}
            for raw in definition.get('options',()):
                if isinstance(raw,dict):originals[raw['id']]=raw
                else:
                    ident,en,zh,gain,cost,kind,outcome,outcome_zh=raw
                    originals[ident]=dict(title=en,title_zh=zh,gain=gain,cost=cost,reward=kind,outcome=outcome,outcome_zh=outcome_zh)
            pool=reward_pool(s,ctx)
            for option in record.get('options',()):
                original=originals.get(option['id'],{})
                kind=original.get('reward')
                if kind not in ('unit','upgrade'):continue
                candidates=[n for n in pool if not n.startswith(MODULE_PREFIX) and (ordinary_zerg_unit(s,n) if kind=='unit' else not ordinary_zerg_unit(s,n))]
                if not candidates:continue
                option.update({key:value for key,value in original.items() if key!='id'})
                option['item']=random.Random(f"{ctx.slay_config.get('run_seed')}:dehaka-event-restore:{record['key']}:{option['id']}").choice(sorted(candidates))
                option['actual_gain']=option.get('gain',0) if option.get('won',True) else 0
        record['dehaka_reward_version']=3
        s._persist_state(ctx)
        return record
    def option_available(module,ctx,option):
        if not enabled(ctx):return old_option_available(module,ctx,option)
        from slay_shop_stock import stock_scope
        with external_reward_scope(ctx),stock_scope(ctx):
            return old_option_available(module,ctx,option)
    events.encounter,events.option_available=encounter,option_available
    old_plan = expedition.checkpoint_plan
    def plan(module, ctx):
        previous = None
        if enabled(ctx):
            rec = expedition.records(module, ctx)
            raw = rec.get('checkpoint_rewards', ctx.slay_config.get('checkpoint_rewards'))
            if isinstance(raw, dict):
                previous = deepcopy(raw)
        result = old_plan(module, ctx)
        if not enabled(ctx):
            return result
        if previous:
            claimed = expedition.records(module, ctx).get('checkpoints', {})
            # The outer commander adapter normally converts forbidden legacy
            # technology rewards into credits. Preserve their identity here so
            # Dehaka receives an organ in that slot rather than extra cash.
            for key, pick in previous.items():
                if key not in claimed and isinstance(pick, str) and key in result:
                    result[key] = pick
        return organ_checkpoint_plan(module, ctx, result)
    expedition.checkpoint_plan = plan
    old_reward_text = expedition.checkpoint_reward_text
    expedition.checkpoint_reward_text = lambda module, reward: reward_text(reward) or old_reward_text(module, reward)
    old_checkpoint = expedition.checkpoint
    def check(ctx, mid, location_ids):
        return checkpoint(s, ctx, mid, location_ids, expedition.checkpoint_plan(s, ctx)) if enabled(ctx) else old_checkpoint(ctx, mid, location_ids)
    expedition.checkpoint = check
    old_victory_items = supplies.victory_items
    supplies.victory_items = lambda module, ctx, mid, nonce=0, previous=(): gene_choices(module, ctx, mid) if enabled(ctx) else old_victory_items(module, ctx, mid, nonce, previous)
    old_claim = supplies.claim
    def claim(module, ctx, mid, n):
        if not enabled(ctx):
            return old_claim(module, ctx, mid, n)
        reward = supplies.offers(module, ctx, mid)
        if reward is None or n not in reward['items'] and not (n is None and not reward['items']):
            return False
        if n is not None and n not in gene_choices(module, ctx, mid):
            return False
        def action():
            __import__('slay_adventure_shop').defer_reward_stock(module, ctx)
            if n is not None:
                unlock_module(state(module, ctx), n[len(MODULE_PREFIX):], 'victory:' + str(mid))
                module.state(ctx).setdefault('purchases', {})[n] = module_counts(state(module, ctx))[n[len(MODULE_PREFIX):]]
            ledger = expedition.records(module, ctx)['battle_supplies']
            ledger['claimed'].append(mid)
            ledger.setdefault('history', {})[str(mid)] = dict(item=n,gene_copies=int(n is not None),dehaka=True)
            return True
        return expedition.transaction(module, ctx, action)
    supplies.claim = claim
    old_offers = supplies.offers
    def offers(module, ctx, mid):
        reward = old_offers(module, ctx, mid)
        if enabled(ctx) and reward is not None:
            # All commander victory choices are genetic. Ordinary army cards,
            # potions and relic drops do not slip through a saved legacy offer.
            reward.update(items=gene_choices(module, ctx, mid), potion=None, relic=None, dehaka=True)
        return reward
    supplies.offers = offers
    old_commit = s.commit_mission
    def commit(ctx, mid):
        result = old_commit(ctx, mid)
        if result and enabled(ctx):
            frozen(s, ctx, mid)
            s._persist_state(ctx)
        return result
    s.commit_mission = commit
    old_commands = gear_rules.mission_native_commands
    gear_rules.mission_native_commands = lambda module, ctx, mid: old_commands(module, ctx, mid) + native_commands(module, ctx, mid)


def install_late(s):
    """Keep commander rules outside content add-ons that install their own shops."""
    if getattr(s, '_dehaka_genetics_late_installed', False):
        return
    s._dehaka_genetics_late_installed = True
    old_can, old_eligible, old_purchase = s.can_buy_shop_item, s._eligible_to_buy, s.purchase
    old_stock, old_candidates, old_sections = s.shop_stock, s.shop_candidates, s.shop_sections
    def permitted(ctx, name):
        return not enabled(ctx) or (allowed_for_config(s,ctx.slay_config,name) if getattr(ctx,'_dehaka_external_reward_scope',False) else shop_allowed(s,ctx.slay_config,name))
    s.can_buy_shop_item = lambda ctx, n, *a, **kw: permitted(ctx, n) and old_can(ctx, n, *a, **kw)
    s._eligible_to_buy = lambda ctx, n: permitted(ctx, n) and old_eligible(ctx, n)
    def purchase(ctx, name, **kwargs):
        if not permitted(ctx, name):
            return False,L('德哈卡的商店不出售单位科技；通用升级照常出售。')
        return old_purchase(ctx, name, **kwargs)
    s.purchase = purchase
    def developer_local_items(ctx):
        if not enabled(ctx) or not __import__('slay_developer_mode').enabled(ctx):
            return []
        return [row['item'] for row in [*shop_units(), *catalog()['modules']] if s.can_buy_shop_item(ctx, row['item'])]
    def stock(ctx):
        result = [n for n in old_stock(ctx) if permitted(ctx, n)]
        # The all-free catalog excludes code=None launcher items. Append every
        # local card here instead of retaining the regular random stock cap.
        result.extend(n for n in developer_local_items(ctx) if n not in result)
        return result
    s.shop_stock = stock
    s.shop_candidates = lambda ctx, *a, **kw: [n for n in old_candidates(ctx, *a, **kw) if permitted(ctx, n)]
    def sections(ctx, stock=None):
        # Hide the two legacy cards only in Dehaka's ordinary Zerg display.
        # Their ownership/rewards and the separate dehaka_unit:: cards remain.
        hidden_ordinary = {'Primal Zergling', 'Primal Hydralisk'} if enabled(ctx) else set()
        result = [(label, kept) for label, names in old_sections(ctx, stock)
                  if (kept := [n for n in names if permitted(ctx, n)
                               and not (label == 'Zerg Units' and n in hidden_ordinary)])]
        for n in developer_local_items(ctx):
            if any(n in names for label, names in result):
                continue
            category = s.shop_category_for_item(n,ctx)
            existing = next((names for label, names in result if label == category), None)
            if existing is None:
                result.append((category, [n]))
            else:
                existing.append(n)
        labels={PRIMAL_UNITS:('Primal Units',L('原始单位')),GENE_SHOP:('Genes',L('基因')),ORGAN_SHOP:('Organs',L('器官'))}
        return [(__import__('slay_expedition').lang(*labels[label]) if label in labels else label,names) for label,names in result]
    s.shop_sections = sections

def make_draft(s, ctx):
    """The returned view is detached from the run, including every nested slot."""
    return deepcopy(view(s, ctx))


def confirm_draft(s, ctx, draft, baseline=None):
    """Revalidate live copies and permissions; persist both editable loadouts."""
    if not enabled(ctx) or not s.state_ready(ctx):
        return False, L('德哈卡指挥官未启用或存档尚未就绪。')
    view(s, ctx)  # Perform the same legacy migration as opening the room.
    current = state(s, ctx)
    migrated = migrate_loadouts(current.get('loadouts', {}))
    current_genes=deepcopy(current.get('gene_loadouts',{}))
    expected=baseline.get('loadouts') if baseline is not None and 'loadouts' in baseline else baseline
    expected_genes=baseline.get('gene_loadouts',{}) if baseline is not None and 'loadouts' in baseline else current_genes
    if baseline is not None and (migrated != expected or current_genes != expected_genes):
        return False, L('配置已在其他窗口更新，请重新打开进化腔。')
    candidate = deepcopy(current)
    candidate['loadouts'] = migrate_loadouts(draft.get('loadouts', {}))
    candidate['gene_loadouts']=deepcopy(draft.get('gene_loadouts',{}))
    unlocked=unlocked_unit_ids(s,ctx)
    for ident in set(candidate['loadouts'])|set(candidate['gene_loadouts']):
        changed=(candidate['loadouts'].get(ident,{})!=migrated.get(ident,{}) or
                 candidate['gene_loadouts'].get(ident,[])!=current_genes.get(ident,[]))
        if changed and ident not in unlocked:return False,L('该单位尚未解锁，请先在商店购买。')
    ok, message = validate_loadout(candidate)
    if not ok:
        return False, message
    if candidate['loadouts'] == current.get('loadouts', {}) and candidate['gene_loadouts']==current_genes:
        return True, L('配置未改变。')
    from slay_expedition import transaction
    def action():
        # Preserve rewards and inventory copies earned while the room was open.
        state(s, ctx)['loadouts'] = deepcopy(candidate['loadouts'])
        state(s, ctx)['gene_loadouts'] = deepcopy(candidate['gene_loadouts'])
        return True, L('改造已确认；下次启动关卡时应用。')
    return transaction(s, ctx, action)

