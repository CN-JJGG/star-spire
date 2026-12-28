"""Presentation quality; never changes prices, effect strength or reward pools."""
from functools import lru_cache

QUALITIES={
    0:('Initial','初始','FFD166'),
    1:('Common','普通','DCE3EB'),
    2:('Uncommon','精良','63D58B'),
    3:('Rare','稀有','64B5FF'),
    4:('Epic','史诗','BA80F5'),
    5:('Legendary','传说','FFAD50'),
    6:('Unit Relic','单位遗物','54DAD1'),
    7:('Event Relic','事件遗物','C4D96C'),
    8:('Commander Relic','指挥官遗物','FFE29A'),
}
UNIT_QUALITY={1:1,2:3,3:4}

@lru_cache(maxsize=4096)
def grade(s,name):
    if name.startswith('dehaka_skill::'):
        from slay_dehaka_shop import rows
        row=rows().get(name)
        if row:return int(row['display_quality'])
    if name.startswith('dehaka_module::'):
        from slay_dehaka_genetics import MODULE_PREFIX, module_rows
        module = module_rows().get(name[len(MODULE_PREFIX):])
        if module is not None:
            return max(1,min(5,int(module.get('display_quality',1))))
    from slay_adventure_gear import split,catalog_entry,effect_quality
    from slay_initial_relics import UNIT_TIERS
    kind,effect=split(name)
    if kind:
        entry=catalog_entry(name)
        if entry.get('mechanics',{}).get('commander_relic'):return 8
        if entry.get('event_only') and not entry.get('evolved_from'):return 7
        if entry.get('initial_only'):return 0
        if entry.get('unit_relic'):return 6
        return max(1,min(5,int(entry.get('display_quality',effect_quality(s,effect)))))
    from slay_balance import quality
    from slay_balance import unit
    if unit(s,name):return 1
    return max(1,min(5,quality(name)))


def quality_name(s,name):
    from slay_expedition import lang
    en,zh,_=QUALITIES[grade(s,name)]
    return lang(en,zh)

def item_color(s,name):
    value=QUALITIES[grade(s,name)][2]
    return tuple(int(value[i:i+2],16)/255 for i in (0,2,4))+(1,)

def entry_color(entry):
    from worlds.sc2 import slay_the_starcraft as s
    return item_color(s,entry.get('canonical_name',entry['id']))

def quality_line(s,name):
    from slay_expedition import lang
    from slay_balance import unit,advanced
    if unit(s,name):return lang('Advanced Unit','进阶兵种') if advanced(s,name) else lang('Unit','兵种')
    if grade(s,name)==8:return lang('Unique · Commander Relic','独特 · 指挥官遗物')
    if grade(s,name)==7:return lang('Event Relic','事件遗物')
    if grade(s,name)==6:return lang('Unit Relic','单位遗物')
    return lang('Quality: ','品质：')+quality_name(s,name)
