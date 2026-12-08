"""Build and install native glossary, hotkey category and alert-icon overlays.

The generator reads an existing active catalog database and its XML providers.
It never writes gameplay races, command cards, abilities or hotkey identities.
Only reviewed real player roots can receive a missing GlossaryAlias=self.
The installer consumes the small generated bundle and does not need the DB.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
import json
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
import xml.etree.ElementTree as ET

BUNDLE_NAME = 'slay_catalog_ui'
UNIT_PATH = 'GameData/SlayCatalogUIUnitData.xml'
BUTTON_PATH = 'GameData/SlayCatalogUIButtonData.xml'
LEGACY_PRESENTATION_PATHS = frozenset({UNIT_PATH, BUTTON_PATH, 'GameData/SlayHotkeyFixes.xml'})
PRESENTATION_FIELDS = {
    'Unit': frozenset({'GlossaryCategory', 'HotkeyCategory', 'GlossaryAlias', 'HotkeyAlias'}),
    'Button': frozenset({'AlertIcon', 'Hotkey', 'HotkeyAlias'}),
}
PAGE_SIZE = 30
RETIRED_UNIT_IDS = frozenset({'AP_SH_BrocktheHERC', 'AP_SH_ZaGara', 'AP_SH_ZaGaraBurrowed'})
# hero-interface.json explicitly names this as a prototype; the public
# AP_InfestedStukov has a different command card and owns customization.
PROTOTYPE_HOTKEY_UNITS = frozenset({'AP_SH_InfestedStukov'})
PRODUCTION_ABILITIES = {'CAbilTrain', 'CAbilBuild', 'CAbilMorph', 'CAbilRevive',
                        'CAbilResearch', 'CAbilArmMagazine', 'CAbilWarpTrain',
                        'CAbilMerge', 'CAbilSpecialize'}
CATEGORIES = [
    ('TerranUnits', '人类单位', 'Terran Units'),
    ('TerranBuildings', '人类建筑', 'Terran Buildings'),
    ('ZergUnits', '异虫单位', 'Zerg Units'),
    ('ZergBuildings', '异虫建筑', 'Zerg Buildings'),
    ('ProtossUnits', '星灵单位', 'Protoss Units'),
    ('ProtossBuildings', '星灵建筑', 'Protoss Buildings'),
    ('PrimalUnits', '原始异虫单位', 'Primal Zerg Units'),
    ('PrimalBuildings', '原始异虫建筑', 'Primal Zerg Buildings'),
    ('InfestedUnits', '被感染人类单位', 'Infested Terran Units'),
    ('InfestedBuildings', '被感染人类建筑', 'Infested Terran Buildings'),
    ('RoyalGuardUnits', '皇家卫队单位', 'Royal Guard Units'),
    ('RoyalGuardBuildings', '皇家卫队建筑', 'Royal Guard Buildings'),
    ('Heroes', '英雄', 'Heroes'),
]
FAMILIES = ('Unit', 'Button', 'Abil', 'Actor', 'Alert', 'Race')
ARRAYS = {'On', 'AbilArray', 'BehaviorArray', 'ValidatorArray', 'EffectArray',
          'WeaponArray', 'SoundArray', 'InfoArray', 'CardLayouts', 'LayoutButtons',
          'Attributes', 'FlagArray', 'EditorFlags', 'TechAliasArray'}
POSITIONAL = {'CardLayouts', 'LayoutButtons'}
NON_CONFIG = re.compile(r'(?:Weapon\d*$|Missile\d*$|Projectile\d*$|Dummy(?:$|_)|'
                        r'Placeholder|Placement|Precursor|MirrorImage|Clone(?:$|_)|'
                        r'ReviveCocoon|ReviveEgg|TrainEgg|DeathModel|Ragdoll|'
                        r'Wreckage|Wreck(?:$|_)|Debris)')


def family(tag):
    return next((f for f in FAMILIES if tag.startswith('C' + f)), None)


def merge(base, patch):
    """Merge SC2 indexed rows; unindexed array rows retain SC2 append behavior."""
    result = deepcopy(base)
    for key, value in patch.attrib.items():
        if key not in ('id', 'parent', 'default', 'defaultclass', 'index', 'removed'):
            for old in list(result):
                if old.tag == key:
                    result.remove(old)
        result.set(key, value)
    counts = Counter(n.tag for n in patch)
    ordinals = Counter()
    for node in patch:
        if node.tag in result.attrib:
            del result.attrib[node.tag]
        candidates = [n for n in result if n.tag == node.tag]
        index = node.get('index')
        if node.tag in POSITIONAL and index is None:
            index = str(ordinals[node.tag])
            ordinals[node.tag] += 1
        if index is not None:
            exact = [n for i, n in enumerate(candidates)
                     if n.get('index', str(i) if node.tag in POSITIONAL else '') == index]
            if not exact and index.isdigit():
                implicit = [n for n in candidates if n.get('index') is None]
                exact = implicit[int(index):int(index) + 1]
            candidates = exact
        elif node.tag in ARRAYS or counts[node.tag] > 1:
            candidates = [n for n in candidates if n.attrib == node.attrib]
        if candidates:
            old = candidates[0]
            place = list(result).index(old)
            result.remove(old)
            if node.get('removed') != '1':
                result.insert(place, merge(old, node))
        elif node.get('removed') != '1':
            result.append(deepcopy(node))
    return result


def value(row, field, default=''):
    node = row.find(field)
    text = node.get('value', default) if node is not None else row.get(field, default)
    context = dict(row.attrib)
    for _ in range(6):
        updated = re.sub(r'##(\w+)##', lambda m: context.get(m.group(1), m.group(0)), text)
        if updated == text:
            break
        text = updated
    return text


def indexed(row, field, index):
    nodes = [n for n in row.findall(field) if n.get('index') == index]
    return nodes[-1].get('value', '') if nodes else ''


def option(row, field, default=''):
    return row.get(field) if row.get(field) is not None else value(row, field, default)


def reachable_submenus(row):
    cards = {option(card, 'CardId'): card for card in row.findall('CardLayouts')}
    if not cards:
        return []
    pending = ['' if '' in cards else next(iter(cards))]
    seen, result = set(), []
    while pending:
        ident = pending.pop()
        if ident in seen or ident not in cards:
            continue
        seen.add(ident)
        for button in cards[ident].findall('LayoutButtons'):
            if option(button, 'Type') != 'Submenu':
                continue
            target = option(button, 'SubmenuCardId')
            result.append({'face': option(button, 'Face'), 'source_card': ident,
                           'target_card': target, 'target_present': target in cards})
            if target in cards:
                pending.append(target)
    return result


def production_slots(ability):
    commands = {n.get('index', ''): option(n, 'DefaultButtonFace')
                for n in ability.findall('CmdButtonArray')
                if n.get('index', '') != 'Cancel' and option(n, 'DefaultButtonFace')}
    infos = ability.findall('InfoArray')
    if not infos:
        infos = [ability]
    for slot in infos:
        button = slot.find('Button')
        face = option(button, 'DefaultButtonFace') if button is not None else ''
        face = face or commands.get(slot.get('index', ''), '')
        if not face:
            face = commands.get('Execute', '') or (next(iter(commands.values())) if len(commands) == 1 else '')
        targets = [n.get('value', '') for n in slot.findall('Unit')]
        if slot.get('Unit'):
            targets.append(slot.get('Unit'))
        yield slot, face, targets


def catalog_files(db_path, workspace):
    """Obtain only confirmed active XML providers; never read reference exports."""
    conn = sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True)
    build_id = dict(conn.execute('select key,value from metadata')).get('build_id')
    rows = conn.execute(
        'select distinct file,source_class,source_name from definitions '
        'where catalog_family in (?,?,?,?,?,?) and source_class in '
        '(\'local_mod\',\'active_component_dependency\')', FAMILIES).fetchall()
    conn.close()
    found = []
    for filename, source_class, source_name in rows:
        p = Path(filename)
        if not p.is_absolute():
            candidates = [workspace / p, workspace / 'StarCraftIIAgent' / p]
            p = next((x for x in candidates if x.is_file()), candidates[0])
        if p.suffix.lower() != '.xml':
            continue
        if p.name in ('SlayCatalogUIUnitData.xml', 'SlayCatalogUIButtonData.xml'):
            continue
        if not p.is_file():
            raise FileNotFoundError('Missing active catalog provider: ' + str(p))
        found.append((p.resolve(), source_class, source_name))
    def component(path):
        return next((p for p in path.parents if p.suffix.lower() in ('.sc2mod', '.sc2campaign')), None)
    components = {component(p) for p, cls, name in found}
    components.discard(None)
    positions = {}
    visiting = set()
    def visit(mod):
        if mod in positions or mod in visiting:
            return
        visiting.add(mod)
        doc = mod / 'DocumentInfo'
        if doc.is_file():
            try:
                dependency_values = ET.parse(doc).getroot().findall('./Dependencies/Value')
            except ET.ParseError:
                # Official engine components may have an intentionally blank
                # cached DocumentInfo; the DB manifest supplies active order.
                dependency_values = []
            for n in dependency_values:
                match = re.search(r'file:([^,]+)', n.text or '', re.I)
                if match:
                    name = Path(match.group(1).replace('\\', '/')).name.casefold()
                    for dep in sorted(components, key=str):
                        if dep.name.casefold() == name:
                            visit(dep)
        visiting.remove(mod)
        positions[mod] = len(positions)
    # Engine expansion layers precede project components even where implicit.
    base_names = ('core.sc2mod', 'liberty.sc2mod', 'swarm.sc2mod', 'void.sc2mod')
    for name in base_names:
        for mod in sorted(components, key=str):
            if mod.name.casefold() == name:
                visit(mod)
    for p, cls, name in sorted(found, key=lambda x: (x[1] == 'local_mod', str(x[0]).lower())):
        mod = component(p)
        if mod is not None:
            visit(mod)
    include_order = {}
    for mod in components:
        base = mod / 'Base.SC2Data'
        includes = base / 'GameData.xml'
        if includes.is_file():
            root = ET.parse(includes).getroot()
            for index, node in enumerate(root):
                if node.get('path'):
                    include_order[(base / node.get('path').replace('\\', '/')).resolve()] = index
    manifest = Path(str(db_path) + '.inputs.json')
    if manifest.is_file():
        data = json.loads(manifest.read_text('utf-8'))
        traversal = data.get('dependencies', {}).get('traversal_order', [])
        manifest_rank = {Path(p).resolve(): i for i, p in enumerate(traversal)}
        if manifest_rank:
            positions.update(manifest_rank)
    # Typed base catalogs are read before their explicitly registered overlays.
    def order(item):
        p, cls, name = item
        text = p.as_posix().lower()
        mod = component(p)
        return (positions.get(mod, 10000), p in include_order, include_order.get(p, -1), text)
    return sorted(set(found), key=order), build_id


class Catalog:
    def __init__(self, files, families=None):
        self.rows = {}
        self.defaults = {}
        self.providers = defaultdict(list)
        self.units_owned = set()
        for path, source_class, source_name in files:
            root = ET.parse(path).getroot()
            for row in root:
                f = family(row.tag)
                if f is None or (families is not None and f not in families):
                    continue
                ident = row.get('id')
                if not ident:
                    if row.get('default') == '1' or row.get('defaultclass') == '1':
                        default = deepcopy(row)
                        default.attrib.clear()
                        self.defaults[row.tag] = merge(self.defaults.get(row.tag, ET.Element(row.tag)), default)
                    continue
                key = f, ident
                self.rows[key] = merge(self.rows[key], row) if key in self.rows else deepcopy(row)
                self.providers[key].append({'file': str(path), 'source_class': source_class, 'source_name': source_name})
                if f == 'Unit' and source_class == 'local_mod':
                    self.units_owned.add(ident)

    @lru_cache(None)
    def effective(self, f, ident, stack=()):
        raw = self.rows.get((f, ident))
        if raw is None:
            return None
        if ident in stack:
            return deepcopy(raw)
        result = ET.Element(raw.tag)
        for tag in sorted((t for t in self.defaults if raw.tag.startswith(t)), key=len):
            result = merge(result, self.defaults[tag])
        parent = raw.get('parent')
        if parent and parent != ident:
            inherited = self.effective(f, parent, stack + (ident,))
            if inherited is not None:
                result = merge(result, inherited)
        result = merge(result, raw)
        result.tag = raw.tag
        for flag in ('default', 'defaultclass'):
            if flag not in raw.attrib:
                result.attrib.pop(flag, None)
        return result

    def aliases(self, ident, field):
        chain = []
        current = ident
        while current and current not in chain:
            chain.append(current)
            row = self.effective('Unit', current)
            target = value(row, field) if row is not None else ''
            if not target or target == current or ('Unit', target) not in self.rows:
                break
            current = target
        return chain


def exclusion(ident, row):
    if indexed(row, 'FlagArray', 'Missile') == '1':
        return 'missile flag'
    if NON_CONFIG.search(ident):
        return 'transient/clone/visual unit ID'
    if 'ObjectType:Projectile' in value(row, 'EditorCategories'):
        return 'projectile editor type'
    if not row.findall('.//LayoutButtons'):
        return 'no effective command-card entries; not a configurable unit'
    return None


def base_category(ident, row, providers, heroes):
    if ident in heroes:
        return 'Heroes'
    structure = indexed(row, 'Attributes', 'Structure') == '1'
    suffix = 'Buildings' if structure else 'Units'
    provider_text = ' '.join(p['file'].lower() for p in providers)
    race = value(row, 'Race').lower()
    if ident.startswith('AP_RG_') or '/slay_royal_guard/' in provider_text:
        faction = 'RoyalGuard'
    elif race.endswith('infestedterran') or ident.startswith(('AP_SI', 'AP_StukovInfested')):
        faction = 'Infested'
    elif ident.startswith(('AP_DH_', 'AP_Primal')) or '/slay_dehaka/' in provider_text or 'primal' in race:
        faction = 'Primal'
    elif race in ('terr', 'terran'):
        faction = 'Terran'
    elif race == 'mengsk':
        category = value(row, 'HotkeyCategory')
        faction = 'RoyalGuard' if 'RoyalGuard' in category else 'Terran'
    elif race in ('prot', 'protoss'):
        faction = 'Protoss'
    elif race == 'zerg' or race.endswith('_zerg'):
        faction = 'Zerg'
    else:
        return None
    return faction + suffix


def playable_roster(payload, units):
    """Read actual player spawn maps and product metadata, not UI name text."""
    galaxy = payload / 'APRogue.galaxy'
    text = galaxy.read_text('utf-8-sig') if galaxy.is_file() else ''
    def block(name):
        match = re.search(r'\bstring\s+' + name + r'\([^)]*\)\s*\{(.*?)^\}', text, re.S | re.M)
        return match.group(1) if match else ''
    replacements = dict(re.findall(r'if\s*\(unitType\s*==\s*"([^"]+)"\)\s*\{\s*return\s*"([^"]+)";', block('APRG_KnownPlayerAPType')))
    hero_evidence = defaultdict(list)
    for function in ('APRG_PlayerCommanderCandidate', 'APRG_FindValidHeroTypeFromIndex'):
        for ident in re.findall(r'"(AP_[^"]+)"', block(function)):
            hero_evidence[ident].append('APRogue.galaxy:' + function)
    for ident in ('AP_K5Kerrigan', 'AP_DH_DehakaCoop', 'AP_InfestedStukov'):
        if ident in units:
            hero_evidence[ident].append('playable hero metadata / public hero ID')
    products = [payload / 'slay_stukov_heart/products.json', payload / 'slay_dehaka/catalog.json',
                payload / 'slay_royal_guard/catalog.json', payload / 'slay_protoss_expansion/catalog.json',
                payload / 'slay_scavengers/catalog.json']
    playable = set(replacements.values())
    for path in products:
        if not path.is_file():
            continue
        data = json.loads(path.read_text('utf-8-sig'))
        entries = list(data.get('items', {}).values()) + list(data.get('units', []))
        for entry in entries:
            if not isinstance(entry, dict) or entry.get('kind') not in ('unit', 'worker', 'building', 'defense', 'mercenary', 'hero', 'leader'):
                continue
            ident = entry.get('unit_id') or entry.get('catalog_id') or entry.get('id')
            if ident and ident in units:
                playable.add(ident)
                if entry.get('kind') in ('hero', 'leader') or indexed(units[ident], 'Attributes', 'Heroic') == '1':
                    hero_evidence[ident].append(str(path.relative_to(payload)))
    # Spawn-map types that are genuinely Heroic are playable even when they
    # are blessings rather than a normal trainable product.
    for ident in playable:
        if ident in units and indexed(units[ident], 'Attributes', 'Heroic') == '1':
            hero_evidence[ident].append('actual player replacement / summon type')
    for ident in RETIRED_UNIT_IDS:
        hero_evidence.pop(ident, None)
        playable.discard(ident)
    return set(hero_evidence), replacements, dict(hero_evidence), playable


def player_production(catalog, units, seeds):
    """Trace production only from known player roots, including submenu owners."""
    reached = {x for x in seeds if x in units}
    pending = list(reached)
    evidence = defaultdict(list)
    while pending:
        owner = pending.pop()
        unit = units[owner]
        for link in unit.findall('AbilArray'):
            nested = link.find('Link')
            ability_id = link.get('Link') or link.get('value') or (nested.get('value') if nested is not None else '')
            ability = catalog.effective('Abil', ability_id) if ability_id else None
            if ability is None:
                continue
            if ability.tag not in PRODUCTION_ABILITIES:
                continue
            for slot, face, targets in production_slots(ability):
                for ident in targets:
                    if ident not in units:
                        continue
                    evidence[ident].append({'owner': owner, 'ability': ability_id,
                                             'slot': slot.get('index'),
                                             'button': face or None})
                    if ident not in reached:
                        reached.add(ident)
                        pending.append(ident)
    return reached, dict(evidence)


def reviewed_glossary_roots(payload, units, heroes, hero_evidence):
    """Small provenance whitelist for real new units, never transient forms."""
    evidence = defaultdict(list)
    for ident in heroes:
        if any('CommanderCandidate' in source or 'FindValidHeroType' in source
               or 'public hero ID' in source for source in hero_evidence.get(ident, [])):
            evidence[ident].extend(hero_evidence[ident])
    for relative in ('slay_dehaka/catalog.json', 'slay_stukov_heart/products.json',
                     'slay_royal_guard/catalog.json', 'slay_protoss_expansion/catalog.json',
                     'slay_scavengers/catalog.json'):
        path = payload / relative
        if not path.is_file():
            continue
        data = json.loads(path.read_text('utf-8-sig'))
        for entry in list(data.get('items', {}).values()) + list(data.get('units', [])):
            if not isinstance(entry, dict) or entry.get('active') is False:
                continue
            if entry.get('kind') not in ('unit', 'worker', 'building', 'defense', 'mercenary', 'hero', 'leader'):
                continue
            ident = entry.get('unit_id') or entry.get('catalog_id') or entry.get('id')
            if ident:
                evidence[ident].append(relative + ':' + entry.get('kind', ''))
    reviewed = {}
    transient = re.compile(r'Cocoon|Egg|Placeholder|Dummy|Clone|MirrorImage|Placement')
    for ident, sources in evidence.items():
        if ident in RETIRED_UNIT_IDS:
            continue
        row = units.get(ident)
        if row is None or exclusion(ident, row) or transient.search(ident):
            continue
        if value(row, 'GlossaryCategory') and value(row, 'GlossaryAlias'):
            continue
        reviewed[ident] = {'sources': sorted(set(sources)),
                          'previous_alias': value(row, 'GlossaryAlias'),
                          'previous_category': value(row, 'GlossaryCategory'),
                          'add_self_alias': not bool(value(row, 'GlossaryAlias'))}
    return reviewed


def write_generated(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.catalog_ui.tmp')
    temporary.write_bytes(data)
    temporary.replace(path)


def render(path, rows):
    root = ET.Element('Catalog')
    root.extend(rows)
    ET.indent(root, space='    ')
    write_generated(path, ET.tostring(root, encoding='utf-8', xml_declaration=True))


def build(db_path, workspace, output=None, extra_files=(), hide_proven_replacements=True, audit_output=None):
    workspace = Path(workspace).resolve()
    output = Path(output or Path(__file__).with_name(BUNDLE_NAME))
    files, build_id = catalog_files(db_path, workspace)
    for path in extra_files:
        files.append((Path(path).resolve(), 'local_mod', 'explicit_final_overlay'))
    catalog = Catalog(files)
    units = {ident: catalog.effective(f, ident) for f, ident in catalog.rows if f == 'Unit'}
    heroes, replacements, hero_evidence, playable = playable_roster(Path(__file__).parent, units)
    playable, production_evidence = player_production(catalog, units, playable | heroes)
    glossary_roots = reviewed_glossary_roots(Path(__file__).parent, units, heroes, hero_evidence)
    hidden = {}
    candidates = {}
    aliases = {}
    alias_conflicts = []
    unknown = []
    for ident, row in units.items():
        if row.get('default') == '1' or row.get('defaultclass') == '1':
            continue
        if ident in RETIRED_UNIT_IDS:
            hidden[ident] = 'explicitly retired Brock/Morton product unit'
            continue
        old_glossary, old_hotkey = value(row, 'GlossaryCategory'), value(row, 'HotkeyCategory')
        if ident in glossary_roots:
            old_glossary = old_glossary or 'reviewed-playable-glossary-root'
        if not old_glossary and not old_hotkey:
            raw = catalog.rows['Unit', ident]
            explicit_hidden = raw.find('HotkeyCategory') is not None and not value(raw, 'HotkeyCategory')
            if ident not in playable or explicit_hidden:
                continue
            # A real production/hero owner with no category can otherwise leave
            # its submenu commands outside the customizable hotkey panel.
            old_hotkey = 'player-owner-with-missing-category'
        reason = exclusion(ident, row)
        if reason:
            hidden[ident] = reason
            continue
        if value(row, 'Race').lower() == 'neut' and not old_hotkey and ident not in playable:
            hidden[ident] = 'neutral glossary-only object, absent from player production and summon roster'
            continue
        category = base_category(ident, row, catalog.providers['Unit', ident], heroes)
        if category is None:
            unknown.append({'unit': ident, 'race': value(row, 'Race'), 'glossary': old_glossary, 'hotkey': old_hotkey})
            continue
        hot_chain = catalog.aliases(ident, 'HotkeyAlias')
        gloss_chain = catalog.aliases(ident, 'GlossaryAlias')
        aliases[ident] = {'hotkey': hot_chain, 'glossary': gloss_chain}
        # Intermediate aliases share the same category, but are not rewritten.
        identity = hot_chain[-1] if old_hotkey else gloss_chain[-1]
        candidates[ident] = {'base': category, 'identity': identity,
                             'glossary': bool(old_glossary),
                             'hotkey': bool(old_hotkey) and ident not in PROTOTYPE_HOTKEY_UNITS}
    replacement_proposals = []
    preliminary = {old: new for old, new in replacements.items()
                   if old in candidates and new in candidates
                   and old not in production_evidence
                   and (new in production_evidence or new in hero_evidence)}
    for old, new in sorted(preliminary.items()):
        consumers = sorted(ident for ident, chains in aliases.items()
                           if ident != old and old in chains['hotkey'][1:] and ident not in preliminary)
        glossary_consumers = sorted(ident for ident, chains in aliases.items()
                                    if ident != old and old in chains['glossary'][1:] and ident not in preliminary)
        replacement_proposals.append({
            'vanilla': old, 'replacement': new,
            'mapping_source': 'Payload/APRogue.galaxy:APRG_KnownPlayerAPType',
            'replacement_production': production_evidence.get(new, []),
            'replacement_hero_spawn': hero_evidence.get(new, []),
            'vanilla_player_production': production_evidence.get(old, []),
            'retained_hotkey_alias_consumers': consumers,
            'retained_glossary_alias_consumers': glossary_consumers,
            'safe_to_hide_categories': not bool(consumers or glossary_consumers),
        })
    if hide_proven_replacements:
        for item in replacement_proposals:
            if item['safe_to_hide_categories']:
                old = item['vanilla']
                hidden[old] = 'proven player AP replacement: ' + item['replacement']
                candidates.pop(old, None)
                aliases.pop(old, None)
    parent = {ident: ident for ident in candidates}
    def root(ident):
        parent.setdefault(ident, ident)
        while parent[ident] != ident:
            parent[ident] = parent[parent[ident]]
            ident = parent[ident]
        return ident
    def union(a, b):
        a, b = root(a), root(b)
        if a != b:
            low, high = sorted((a, b), key=str.casefold)
            parent[high] = low
    accepted_aliases = []
    for ident, chains in aliases.items():
        for field, chain in chains.items():
            if not candidates[ident][field]:
                continue
            for proxy in chain[1:]:
                proxy_row = units.get(proxy)
                reason = exclusion(proxy, proxy_row) if proxy_row is not None else 'missing alias target'
                if reason:
                    alias_conflicts.append({'unit': ident, 'field': field, 'target': proxy, 'reason': reason})
                    continue
                proxy_base = base_category(proxy, proxy_row, catalog.providers['Unit', proxy], heroes)
                source_base = candidates[ident]['base']
                special = source_base.startswith(('RoyalGuard', 'Infested', 'Primal'))
                if special and not proxy.startswith('AP_') and proxy_base != source_base:
                    alias_conflicts.append({'unit': ident, 'field': field, 'target': proxy,
                                            'reason': 'subfaction aliases vanilla identity; preserve vanilla category, delegate Alias repair'})
                    continue
                union(ident, proxy)
                accepted_aliases.append((ident, field, proxy))
    groups = defaultdict(list)
    for ident in parent:
        groups[root(ident)].append(ident)
    by_category = defaultdict(list)
    group_info = {}
    def category_priority(category):
        return 3 if category == 'Heroes' else 2 if category.startswith(('RoyalGuard', 'Infested', 'Primal')) else 1
    for identity, members in groups.items():
        bases = [candidates[x]['base'] for x in members if x in candidates]
        category = sorted(bases, key=lambda b: (-category_priority(b), b))[0]
        faction = re.sub(r'(Units|Buildings)$', '', category)
        if category != 'Heroes' and any(x == faction + 'Buildings' for x in bases):
            category = faction + 'Buildings'
        hot = {aliases[x]['hotkey'][-1] for x in members if x in candidates and candidates[x]['hotkey']}
        gloss = {aliases[x]['glossary'][-1] for x in members if x in candidates and candidates[x]['glossary']}
        weight = max(len(hot), len(gloss), 1)
        group_info[identity] = {'base': category, 'members': members,
                                'hotkey_count': len(hot), 'glossary_count': len(gloss), 'weight': weight}
        by_category[category].append(identity)
    placement = {}
    strings = {'zhCN': {}, 'enUS': {}}
    pages = []
    for category, zh, en in CATEGORIES:
        identities = sorted(set(by_category.get(category, [])), key=str.casefold)
        chunks = [[]]
        used = 0
        for identity in identities:
            weight = group_info[identity]['weight']
            if weight > PAGE_SIZE:
                raise ValueError('An alias group exceeds page capacity: ' + identity)
            if used + weight > PAGE_SIZE:
                chunks.append([])
                used = 0
            chunks[-1].append(identity)
            used += weight
        for page, members in enumerate(chunks):
            suffix = '_%02d' % (page + 1) if len(chunks) > 1 else ''
            key = 'Unit/Category/Slay_' + category + suffix
            for locale, label in [('zhCN', zh), ('enUS', en)]:
                label = label + (' ' + str(page + 1) if len(chunks) > 1 else '')
                strings[locale][key] = label
                strings[locale]['UI/HelpMenuDialogTechGlossary_Control_' + key] = label
            pages.append({'base': category, 'page': page + 1, 'key': key, 'identities': members,
                          'hotkey_count': sum(group_info[x]['hotkey_count'] for x in members),
                          'glossary_count': sum(group_info[x]['glossary_count'] for x in members),
                          'capacity_used': sum(group_info[x]['weight'] for x in members)})
            for identity in members:
                placement[identity] = key
    patches = {}
    for ident, item in candidates.items():
        key = placement[root(ident)]
        patch = patches.setdefault(ident, {})
        if item['glossary']:
            patch['GlossaryCategory'] = key
        if item['hotkey']:
            patch['HotkeyCategory'] = key
    for ident, field, proxy in accepted_aliases:
        category_field = 'HotkeyCategory' if field == 'hotkey' else 'GlossaryCategory'
        patches.setdefault(proxy, {})[category_field] = placement[root(ident)]
    for ident in hidden:
        patches[ident] = {'GlossaryCategory': '', 'HotkeyCategory': ''}
    for ident in PROTOTYPE_HOTKEY_UNITS:
        if ident in units:
            patches.setdefault(ident, {})['HotkeyCategory'] = ''
            if ident in candidates:
                candidates[ident]['hotkey'] = False
    for ident, evidence in glossary_roots.items():
        if ident in candidates and evidence['add_self_alias']:
            patches.setdefault(ident, {})['GlossaryAlias'] = ident
    unit_rows = []
    for ident, fields in sorted(patches.items()):
        row = ET.Element('CUnit', id=ident)
        for field, text in fields.items():
            ET.SubElement(row, field, value=text)
        unit_rows.append(row)
    included = {ident: {
        'category': placement[root(ident)],
        'hotkey_root': aliases[ident]['hotkey'][-1],
        'glossary_root': aliases[ident]['glossary'][-1],
        'root_group': root(ident),
        'configurable': item['hotkey'],
    } for ident, item in candidates.items()}
    submenu_owners = []
    for ident, item in included.items():
        if not item['configurable']:
            continue
        for submenu in reachable_submenus(units[ident]):
            submenu_owners.append({'unit': ident, 'hotkey_owner': item['hotkey_root'],
                                   'category': item['category'], **submenu})
    button_rows = []
    alert_evidence = []
    for f, ident in sorted(catalog.rows):
        if f != 'Button':
            continue
        row = catalog.effective(f, ident)
        if row.get('default') == '1' or row.get('defaultclass') == '1':
            continue
        icon, alert_icon = value(row, 'Icon'), value(row, 'AlertIcon')
        if not icon or alert_icon or '#' in icon:
            continue
        patch = ET.Element('CButton', id=ident)
        ET.SubElement(patch, 'AlertIcon', value=icon)
        button_rows.append(patch)
        alert_evidence.append({'button': ident, 'icon': icon, 'source': 'effective CButton.Icon'})
    button_fills = {x['button']: x['icon'] for x in alert_evidence}
    production_notify = []
    for f, ident in sorted(catalog.rows):
        if f != 'Abil':
            continue
        ability = catalog.effective(f, ident)
        if ability.tag not in PRODUCTION_ABILITIES:
            continue
        if ability.get('default') == '1' or ability.get('defaultclass') == '1':
            continue
        for slot, face, targets in production_slots(ability):
            face_node = catalog.effective('Button', face) if face else None
            alert = value(slot, 'Alert', value(ability, 'Alert'))
            alert_node = catalog.effective('Alert', alert) if alert else None
            production_notify.append({
                'ability': ident, 'type': ability.tag, 'slot': slot.get('index'),
                'button': face, 'alert': alert,
                'button_icon': value(face_node, 'Icon') if face_node is not None else '',
                'button_alert_icon': (button_fills.get(face) or value(face_node, 'AlertIcon')) if face_node is not None else '',
                'static_alert_icon': value(alert_node, 'Icon') if alert_node is not None else '',
                'targets': targets,
                'notification_disabled': not bool(alert),
            })
    unit_icons = {}
    for f, ident in catalog.rows:
        if f != 'Actor' or catalog.rows[f, ident].tag != 'CActorUnit':
            continue
        actor = catalog.effective(f, ident)
        unit_id = option(actor, 'unitName') or ident
        icon = value(actor, 'UnitIcon')
        if unit_id in units and icon and '#' not in icon:
            unit_icons.setdefault(unit_id, icon)
    for chain in production_notify:
        face = chain['button']
        if chain['notification_disabled'] or not face or chain['button_alert_icon'] or chain['static_alert_icon']:
            continue
        target = next((unit for unit in chain['targets'] if unit in unit_icons), None)
        if target is None:
            continue
        icon = unit_icons[target]
        if face not in button_fills:
            patch = ET.Element('CButton', id=face)
            ET.SubElement(patch, 'AlertIcon', value=icon)
            button_rows.append(patch)
            button_fills[face] = icon
            alert_evidence.append({'button': face, 'icon': icon,
                                   'source': 'produced unit CActorUnit.UnitIcon', 'unit': target})
        chain['button_alert_icon'] = button_fills[face]
    for chain in production_notify:
        if chain['button'] in button_fills:
            chain['button_alert_icon'] = button_fills[chain['button']]
    render(output / 'Base.SC2Data' / UNIT_PATH, unit_rows)
    render(output / 'Base.SC2Data' / BUTTON_PATH, button_rows)
    include_paths = [UNIT_PATH] + ([BUTTON_PATH] if button_rows else [])
    (output / 'catalogs.json').write_text(json.dumps(include_paths, indent=2) + '\n', 'utf-8')
    for locale, values in strings.items():
        p = output / (locale + '.SC2Data/LocalizedData/GameStrings.txt')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(''.join(k + '=' + v + '\n' for k, v in sorted(values.items())), 'utf-8')
    report = {'build_id': build_id, 'source_db': str(Path(db_path).resolve()),
              'provider_files': len(files), 'unit_patches': len(unit_rows),
              'button_alert_icon_patches': len(button_rows), 'page_size': PAGE_SIZE,
              'base_categories': len(CATEGORIES), 'pages': pages,
              'hidden_non_config': hidden, 'unclassified': unknown,
              'included_units': included,
              'customizable_roots': sorted({r['hotkey_root'] for r in included.values() if r['configurable'] and r['hotkey_root'] not in hidden}),
              'reachable_submenu_owners': submenu_owners,
              'alias_chains': aliases, 'alert_icon_patches': alert_evidence,
              'identity_groups': group_info,
              'playable_hero_evidence': hero_evidence,
              'reviewed_glossary_visibility_roots': {ident: item for ident, item in glossary_roots.items() if ident in candidates},
              'vanilla_replacement_proposals': replacement_proposals,
              'alias_conflicts': alias_conflicts,
              'production_notify_summary': {
                  'commands_audited': len(production_notify),
                  'intentionally_disabled': sum(x['notification_disabled'] for x in production_notify),
                  'with_static_alert_icon': sum(bool(x['static_alert_icon']) for x in production_notify),
                  'with_button_alert_icon_after_fill': sum(bool(x['button_alert_icon']) for x in production_notify),
              },
              'production_notify_missing_icons': [x for x in production_notify
                  if not x['notification_disabled'] and x['button'] and not x['button_alert_icon'] and not x['static_alert_icon']],
              'production_notify_examples': [x for x in production_notify
                  if x['button'] in button_fills and x['ability'].startswith(('AP_SH_Product', 'AP_RG_', 'AP_DH_'))][:20],
              'vanilla_duplicate_hiding': 'proven replacements hidden at category layer' if hide_proven_replacements else 'proposal only; not applied',
              'modified_fields': ['CUnit.GlossaryCategory', 'CUnit.HotkeyCategory', 'CUnit.GlossaryAlias (reviewed roots only)', 'CButton.AlertIcon'],
              'runtime_validated': False}
    audit_output = Path(audit_output or Path(db_path).parent.parent / 'help-alerts/catalog-ui-build-report.json')
    audit_output.parent.mkdir(parents=True, exist_ok=True)
    previous = output / 'build-report.json'
    if previous.is_file():
        archived = audit_output.with_name('catalog-ui-build-report-before-final.json')
        if not archived.exists():
            shutil.copy2(previous, archived)
        previous.unlink()
    write_generated(audit_output, (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    manifest = {
        'schema_version': 1, 'source_build_id': build_id,
        'policy': {'base_categories': 13, 'page_size': PAGE_SIZE,
                   'hide_proven_replacements_by_default': True,
                   'replacement_gate': 'explicit player mapping plus reachable AP production/hero spawn; no retained alias consumer'},
        'counts': {k: report[k] for k in ('unit_patches', 'button_alert_icon_patches')},
        'page_count': len(pages),
        'hidden_replaced_vanilla': [x for x, reason in hidden.items() if reason.startswith('proven player AP replacement:')],
        'retired_hidden_units': sorted(RETIRED_UNIT_IDS),
        'modified_fields': report['modified_fields'],
        'reviewed_glossary_alias_roots': sorted(ident for ident, item in glossary_roots.items() if ident in candidates and item['add_self_alias']),
        'files': {},
    }
    for rel in ['Base.SC2Data/' + p for p in include_paths] + ['zhCN.SC2Data/LocalizedData/GameStrings.txt', 'enUS.SC2Data/LocalizedData/GameStrings.txt']:
        manifest['files'][rel] = hashlib.sha256((output / rel).read_bytes()).hexdigest()
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', 'utf-8')
    report['audit_report'] = str(audit_output.resolve())
    return report


def _write_target(path, data):
    if path.is_file() and path.read_bytes() == data:
        return
    if path.exists():
        backup = path.with_name(path.name + '.slay_catalog_ui.bak')
        if not backup.exists():
            shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def native_catalog_paths(target):
    """Read registered catalogs without relying on ripgrep ignore rules or a DB.

    Native typed catalogs load without an Includes entry (official UnitData.xml
    is an example). Includes also register nested provider paths. Keep both.
    """
    base = Path(target) / 'Base.SC2Data'
    paths, seen, visiting = [], set(), set()
    def add(path):
        path = path.resolve()
        if path in visiting:
            raise ValueError('Cyclic native catalog registration: ' + str(path))
        if path in seen or not path.is_file():
            return
        if not path.is_relative_to(base.resolve()):
            raise ValueError('Catalog registration escapes Base.SC2Data: ' + str(path))
        seen.add(path)
        # Only an Includes document recurses; catalog documents are returned.
        with path.open('rb') as stream:
            head = stream.read(512)
        if b'<Includes' not in head:
            paths.append(path)
            return
        visiting.add(path)
        for node in ET.parse(path).getroot():
            if node.get('path'):
                add(base / node.get('path').replace('\\', '/'))
        visiting.remove(path)
    for name in ('UnitData.xml', 'ButtonData.xml', 'AbilData.xml'):
        add(base / 'GameData' / name)
    add(base / 'GameData.xml')
    return paths


def install_native_fields(target, rows, legacy_path):
    """Apply only reviewed presentation fields to actual native providers.

    Do not create another same-mod declaration in a late presentation catalog.
    When authored content already repeats an ID, synchronize our small field
    set on every declaration, so neither parser precedence nor include order
    can replay its old category/identity. Dependencies receive a standard typed
    local override. Legacy presentation members are left untouched and are
    unregistered by the caller; the native loader rejects empty Catalogs.
    """
    target = Path(target)
    base = (target / 'Base.SC2Data').resolve()
    desired = {}
    for row in rows:
        f = 'Unit' if row.tag in ('CUnit', 'CUnitHero') else 'Button' if row.tag == 'CButton' else None
        if f is None or not row.get('id'):
            raise ValueError('Unexpected presentation row: ' + row.tag)
        if set(row.attrib) != {'id'} or any(n.tag not in PRESENTATION_FIELDS[f] for n in row):
            raise ValueError('Non-presentation field in native overlay: ' + row.get('id'))
        desired[f, row.get('id')] = row
    legacy = {p.casefold() for p in LEGACY_PRESENTATION_PATHS}
    documents, providers = {}, defaultdict(list)
    for path in native_catalog_paths(target):
        rel = path.relative_to(base.resolve()).as_posix()
        if rel.casefold() in legacy:
            continue
        data = path.read_bytes()
        if b'<CUnit' not in data and b'<CButton' not in data:
            continue
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        root = ET.fromstring(data, parser=parser)
        for row in root:
            if not isinstance(row.tag, str):
                continue
            f = 'Unit' if row.tag in ('CUnit', 'CUnitHero') else 'Button' if row.tag == 'CButton' else None
            key = f, row.get('id')
            if key in desired:
                documents[path] = root
                providers[key].append((path, row))
    changed, created, synchronized = set(), [], []
    for key, patch in sorted(desired.items()):
        matches = providers.get(key, [])
        if not matches:
            path = (base / 'GameData' / (key[0] + 'Data.xml')).resolve()
            if path not in documents:
                documents[path] = ET.parse(path).getroot() if path.is_file() else ET.Element('Catalog')
            row = ET.SubElement(documents[path], patch.tag, id=key[1])
            matches = [(path, row)]
            created.append({'family': key[0], 'id': key[1], 'provider': path.relative_to(base).as_posix()})
            changed.add(path)
        if len(matches) > 1:
            synchronized.append({'family': key[0], 'id': key[1], 'declarations': len(matches)})
        for path, row in matches:
            for field in patch:
                old = row.findall(field.tag)
                if len(old) == 1 and old[0].attrib == field.attrib and row.get(field.tag) is None:
                    continue
                row.attrib.pop(field.tag, None)
                for node in old:
                    row.remove(node)
                row.append(deepcopy(field))
                changed.add(path)
    for path in sorted(changed, key=str):
        root = documents[path]
        ET.indent(root, space='    ')
        _write_target(path, ET.tostring(root, encoding='utf-8', xml_declaration=True))
    return {'mode': 'native_provider_fields', 'rows': len(desired),
            'changed_files': [p.relative_to(base).as_posix() for p in sorted(changed, key=str)],
            'new_typed_overrides': created, 'synchronized_declarations': synchronized,
            'legacy_input_only': legacy_path}


def install(source, sc2_root):
    """Install a generated final UI overlay; call after gameplay and hotkey bundles."""
    bundle = Path(source) / BUNDLE_NAME
    target = Path(sc2_root) / 'Mods/ArchipelagoTriggers.SC2Mod'
    manifest = bundle / 'catalogs.json'
    if not manifest.is_file():
        raise FileNotFoundError('Catalog UI bundle has not been generated: ' + str(manifest))
    native_results = []
    for path in json.loads(manifest.read_text('utf-8')):
        src = bundle / 'Base.SC2Data' / path
        native_results.append(install_native_fields(target, ET.parse(src).getroot(), path))
    include = target / 'Base.SC2Data/GameData.xml'
    root = ET.parse(include).getroot() if include.exists() else ET.Element('Includes')
    paths = json.loads(manifest.read_text('utf-8'))
    for node in list(root):
        if node.get('path', '').casefold() in {p.casefold() for p in LEGACY_PRESENTATION_PATHS}:
            root.remove(node)
    ET.indent(root, space='    ')
    _write_target(include, ET.tostring(root, encoding='utf-8', xml_declaration=True))
    for locale in ('zhCN', 'enUS'):
        src = bundle / (locale + '.SC2Data/LocalizedData/GameStrings.txt')
        dest = target / (locale + '.SC2Data/LocalizedData/GameStrings.txt')
        dest.parent.mkdir(parents=True, exist_ok=True)
        rows = src.read_text('utf-8-sig').splitlines()
        keys = {line.partition('=')[0] for line in rows if '=' in line}
        old = dest.read_text('utf-8-sig').splitlines() if dest.exists() else []
        keep = [line for line in old if line.partition('=')[0] not in keys
                and not line.startswith(('Unit/Category/Slay_', 'UI/HelpMenuDialogTechGlossary_Control_Unit/Category/Slay_'))]
        _write_target(dest, ('\n'.join(keep + rows) + '\n').encode('utf-8'))
    return {'catalog_inputs': paths, 'target': str(target), 'native_providers': native_results,
            'legacy_catalogs_unregistered': sorted(LEGACY_PRESENTATION_PATHS)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True)
    parser.add_argument('--workspace', default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument('--output')
    parser.add_argument('--extra', action='append', default=[])
    parser.add_argument('--hide-proven-replacements', action='store_true', default=True)
    parser.add_argument('--keep-proven-replacements-visible', action='store_false', dest='hide_proven_replacements')
    parser.add_argument('--audit-output')
    args = parser.parse_args()
    result = build(args.db, args.workspace, args.output, args.extra, args.hide_proven_replacements, args.audit_output)
    print(json.dumps({k: result[k] for k in ('build_id', 'provider_files', 'unit_patches', 'button_alert_icon_patches', 'base_categories')}, ensure_ascii=False))
