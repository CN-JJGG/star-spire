"""Infested commander supply track and per-battle vodka configuration."""
from slay_expedition import lang
from functools import lru_cache

RELIC = 'commander_infested_vodka'
TRACK = 'Infested Terran'
INFESTED = frozenset(('Infested Marine', 'Infested Siege Tank', 'Infested Diamondback',
    'Bullfrog', 'Infested Banshee', 'Infested Liberator', 'Infested Bunker', 'Infested Missile Turret'))
# Common mercenaries contribute to the relic without becoming exclusive supplies.
INFESTED_TYPES = INFESTED | frozenset(('Infested Medics', 'Infested Siege Breakers', 'Infested Dusk Wings'))
UNIT_GAMEPLAY_RACES = {}

@lru_cache(maxsize=8192)
def specialty(s, name):
    item = s._item_table().get(name)
    # Shared weapon/armor upgrades list infested units as affected parents too.
    # Being affected does not make those upgrades commander-exclusive.
    if (name in s.RACE_WEAPON_ARMOR_UPGRADE_ITEMS or name in s.REDUNDANT_BASIC_STAT_UPGRADE_ITEMS
            or s._is_general_upgrade_item(name) or s._is_explicit_race_global_upgrade(name)):
        return False
    # Contracts and mercenary variants remain on their existing common track.
    if s._is_mercenary_unit(name, item) or s.shop_category_for_item(name) == 'Mercenaries':
        return False
    if name in INFESTED:return True
    # Canonical AP ownership stays separate from compatibility beneficiaries.
    # The shop's expanded parent list also contains ordinary Marine/Marauder
    # upgrades which infested counterparts may share without owning that SKU.
    table=s._item_table()
    ownership=getattr(s,'_AP_ITEM_PARENTS',None)
    parents=set()
    if ownership is not None:
        parents.update(str(parent) for parent in ownership.child_item_to_parent_items.get(name,()))
        if not parents:
            rule=ownership.parent_present.get(getattr(item,'parent',None))
            if rule is not None:parents.update(str(parent) for parent in rule.parent_items())
    parent=s._parent_item_name(item) if item is not None else None
    if parent in table:parents.add(parent)
    parents={parent for parent in parents if parent in table and
             s._is_specific_upgrade_parent_type(str(getattr(getattr(table[parent],'type',None),'display_name','')))}
    return bool(parents) and parents<=INFESTED

def bonuses(s, c, mid=None):
    from slay_commanders import active
    from slay_balance import unit
    from slay_gear_rules import mission_snapshot
    snapshot = mission_snapshot(s, c, mid) if mid is not None else None
    if snapshot is not None and snapshot.get('commander_stukov_version')==3 and 'commander_stukov' in snapshot:
        return dict(snapshot['commander_stukov'])
    enabled = active(s, c, RELIC)
    if snapshot is not None:
        enabled = any(e['name'] == 'relic::' + RELIC for e in snapshot.get('sources', []))
    result = dict(enabled=int(enabled), terran=0, zerg=0, infested=0)
    if enabled:
        for name, count in s._logic_owned_item_counts(c).items():
            if count <= 0: continue
            item = s._item_table().get(name)
            # Infested defenses are also unit unlocks; technology cards never count.
            if not unit(s, name) and name not in INFESTED: continue
            race = UNIT_GAMEPLAY_RACES.get(name, getattr(getattr(item, 'race', None), 'name', '').lower())
            if race in ('terran', 'zerg'): result[race] += 1
            if name in INFESTED_TYPES: result['infested'] += 1
    if snapshot is not None:
        snapshot['commander_stukov'] = result.copy()
        snapshot['commander_stukov_version'] = 3
    return result

def description(s, c, mid=None):
    b = bonuses(s, c, mid)
    return lang(
        f"Terran unit types: {b['terran']}; infested troops damage +{b['terran']*2}%\n"
        f"Zerg unit types: {b['zerg']}; infested troops life +{b['zerg']*2}%\n"
        f"Infested troop types: {b['infested']}; non-infested Terran/Zerg unit mineral and vespene gas training costs -{min(33, b['infested']*3)}% (rounded; maximum 33%)",
        f"人类：{b['terran']} 种兵种；感染部队伤害 +{b['terran']*2}%\n"
        f"异虫：{b['zerg']} 种兵种；感染部队生命值 +{b['zerg']*2}%\n"
        f"感染部队：{b['infested']} 种兵种；非感染人类与异虫单位训练的晶体矿和高能瓦斯消耗 -{min(33, b['infested']*3)}%（四舍五入，上限33%）")

def native_command(s, c, mid):
    b = bonuses(s, c, mid)
    b['infested'] = min(11, b['infested'])
    return '?SlayStukov ' + ' '.join(str(b[k]) for k in ('enabled', 'terran', 'zerg', 'infested')) + ' ' + __import__('slay_stukov_heart_products').construction_packet(s, c)

def patch_client_announcements(ap_root):
    """The guarded step flushes after checkpoint detection, with safe retry."""
    from pathlib import Path
    path = Path(ap_root) / 'worlds/sc2/client.py'
    text = path.read_text('utf-8-sig')
    old = '''            if not self.ctx.announcements.empty():
                message = self.ctx.announcements.get(timeout=1)
                await self.chat_send("?SendMessage " + message)
                self.ctx.announcements.task_done()'''
    batched = '''            for _ in range(4):
                try:
                    message = self.ctx.announcements.get_nowait()
                except __import__('queue').Empty:
                    break
                await self.chat_send("?SendMessage " + message)
                self.ctx.announcements.task_done()'''
    updated = text.replace(old, '').replace(batched, '')
    if 'message = self.ctx.announcements.get' in updated:
        raise RuntimeError('An unknown announcement drain would bypass safe retry')
    if updated != text:
        path.unlink()
        path.write_text(updated,'utf-8')

def install_native(feature, player_mod, trigger_mod):
    """Append the existing SCV ability to Terran bases without replacing cards."""
    from pathlib import Path
    import copy
    import xml.etree.ElementTree as E
    E.register_namespace('xsi', 'http://www.w3.org/2001/XMLSchema-instance')
    root = E.parse(feature).getroot()
    path = Path(player_mod) / 'Base.SC2Data/GameData/UnitData.xml'
    document = E.parse(path, parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True)))
    units = document.getroot()
    remaining = E.Element('Catalog')
    bases = {'AP_CommandCenter', 'AP_OrbitalCommand', 'AP_PlanetaryFortress'}
    for node in root:
        if node.tag != 'CUnit' or node.get('id') not in bases:
            remaining.append(copy.deepcopy(node)); continue
        unit = next(n for n in units if n.tag == 'CUnit' and n.get('id') == node.get('id'))
        if not any(n.get('Link') == 'AP_SICommandCenterTrain' for n in unit.findall('AbilArray')):
            unit.append(copy.deepcopy(node.find('AbilArray')))
        card = unit.findall('CardLayouts')[0]
        if not any(n.get('AbilCmd') == 'AP_SICommandCenterTrain,Train1' for n in card.findall('LayoutButtons')):
            card.append(copy.deepcopy(node.find('CardLayouts/LayoutButtons')))
    E.indent(document, space='    ')
    content = E.tostring(units, encoding='utf-8', xml_declaration=True)
    if path.read_bytes() != content:
        path.unlink()
        path.write_bytes(content)
    E.indent(remaining, space='    ')
    target = Path(trigger_mod) / 'Base.SC2Data/GameData/SlayStukov.xml'
    content = E.tostring(remaining, encoding='utf-8', xml_declaration=True)
    if not target.exists() or target.read_bytes() != content:
        if target.exists(): target.unlink()
        target.write_bytes(content)
