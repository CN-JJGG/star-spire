"""Read-only ability-preload audit for the native activation compatibility fix.

This module never edits catalogs, unit statistics, abilities or generated
scripts. Missing preloads require a separately approved authored source edit.
"""
from pathlib import Path
import xml.etree.ElementTree as E

FIXED = {key: ('ArchonWarp', 'APRogueBuildDrakkenLaserDrill') for key in
         ('SCV', 'AP_SCV', 'Drone', 'AP_Drone', 'Probe', 'AP_Probe')}
FIXED.update({
    'Nexus': ('APRogueBuildProtossMercenaryStructure',),
    'AP_Nexus': ('APRogueBuildProtossMercenaryStructure',),
    'Spectre': ('TacNukeStrike',), 'AP_Spectre': ('TacNukeStrike',),
    'AP_ZealotAiur': ('AP_VoidZealotWhirlwind',),
    'AP_NovaHero': ('APRogueNovaCombine',),
    'APRogueProtossMercenaryStructure': ('APRogueSummonProtossMercenaries',),
})


def _documents(mod):
    base = Path(mod) / 'Base.SC2Data'
    include = base / 'GameData.xml'
    result = []
    # SC2 loads the standard typed UnitData.xml implicitly, even components
    # such as ArchipelagoPlayer which have no custom GameData.xml includes.
    implicit = base / 'GameData/UnitData.xml'
    if implicit.is_file():
        result.append((implicit.resolve(), E.parse(implicit).getroot()))
    for item in E.parse(include).getroot() if include.is_file() else ():
        relative = item.get('path')
        if not relative:
            continue
        path = (base / relative.replace('\\', '/')).resolve()
        if path.is_relative_to(base.resolve()) and path.is_file() and all(path != previous for previous, doc in result):
            result.append((path, E.parse(path).getroot()))
    return result


def audit_native(source, player_mod, trigger_mod):
    """Report concrete existing unit IDs and missing links without writing."""
    source = Path(source)
    definitions = {}
    for path, document in _documents(player_mod) + _documents(trigger_mod):
        for node in document:
            if isinstance(node.tag, str) and node.tag.startswith('CUnit') and node.get('id'):
                definitions.setdefault(node.get('id'), []).append((path, node))
    plan = {identity: set(abilities) for identity, abilities in FIXED.items() if identity in definitions}
    for identity in definitions:
        lower = identity.casefold()
        if lower.endswith('weapon'):
            continue
        if 'colossus' in lower:
            plan.setdefault(identity, set()).add('SlayUnstableColossusAttack')
        if 'spinecrawler' in lower:
            plan.setdefault(identity, set()).add('SlayStretchySpinesAttack')
        if 'burrowed' in lower or ('sieged' in lower and ('tank' in lower or 'siege' in lower)):
            plan.setdefault(identity, set()).update(('move', 'stop'))
    rows = []
    for identity, abilities in sorted(plan.items()):
        present = set()
        # Independent included rows append data in component/dependency order.
        # Record direct providers; an unknown external parent is not assumed.
        for path, node in definitions[identity]:
            present.update(child.get('Link') for child in node.findall('AbilArray') if child.get('removed') != '1')
        missing = sorted(abilities - present)
        rows.append(dict(unit=identity, expected=sorted(abilities), missing=missing,
                         providers=[str(path) for path, node in definitions[identity]]))
    return dict(read_only=True, audited_units=len(rows),
                missing_units=sum(bool(row['missing']) for row in rows),
                missing_links=sum(len(row['missing']) for row in rows), units=rows,
                limit='Direct included definitions only; external native parent abilities require provider evidence')
