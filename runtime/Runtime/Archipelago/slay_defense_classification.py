"""Shared reviewed defense identities for native scopes and Python item pools.

This module never infers a defense from a weapon, an AI flag, a UI category or a
substring. The manifest records the real emplacement forms and their evidence.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

BUNDLE = Path(__file__).with_suffix('')
SCRIPT_NAME = 'SlayDefenseClassification.galaxy'
INCLUDE = 'include "Scripts/SlayDefenseClassification"'
RUNTIME_RESOURCES = (
    'slay_defense_classification.py',
    'slay_defense_classification/manifest.json',
    'slay_defense_classification/' + SCRIPT_NAME,
)


@lru_cache(maxsize=1)
def manifest():
    return json.loads((BUNDLE / 'manifest.json').read_text('utf-8'))


@lru_cache(maxsize=1)
def defense_types():
    values = [ident for row in manifest()['families'] for ident in row['units']]
    if len(values) != len(set(values)):
        raise ValueError('Duplicate defense identity')
    if set(values) & set(manifest()['nondefense_examples']):
        raise ValueError('Defense and nondefense identities overlap')
    return frozenset(values)


@lru_cache(maxsize=1)
def defense_items():
    return frozenset(item for row in manifest()['families'] for item in row['items'])


def is_defensive_structure_type(unit_type):
    return unit_type in defense_types()


def is_nondefensive_structure_type(unit_type, is_structure):
    return bool(is_structure and unit_type and not is_defensive_structure_type(unit_type))


def scope_matches(unit_type, scope, *, is_structure):
    """Pure classification only; callers retain owner/alive/missile filters."""
    if scope == 'all':
        return bool(unit_type)
    if scope == 'defense':
        return is_defensive_structure_type(unit_type)
    if scope == 'nondefense_structure':
        return is_nondefensive_structure_type(unit_type, is_structure)
    if scope == 'mobile':
        return bool(unit_type and not is_structure)
    raise ValueError('Unknown native scope ' + str(scope))


def galaxy_text():
    lines = [
        '// Generated from slay_defense_classification/manifest.json.',
        '// Exact native identities, including real lift/root/burrow forms.',
        '// Keep owner, alive, missile and targetability filters at call sites.',
        'bool APRG_DefenseType(string unitType) {',
        '    return',
    ]
    values = sorted(defense_types())
    for index, ident in enumerate(values):
        lines.append('        unitType == ' + json.dumps(ident) + (';' if index == len(values)-1 else ' ||'))
    lines += [
        '}',
        '',
        'bool APRG_NonDefenseStructureType(string unitType) {',
        '    return unitType != "" && UnitTypeTestAttribute(unitType, c_unitAttributeStructure) && !APRG_DefenseType(unitType);',
        '}',
        '',
    ]
    return '\n'.join(lines)


def build():
    path = BUNDLE / SCRIPT_NAME
    data = galaxy_text().encode('utf-8')
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)
    return {'defense_types': len(defense_types()), 'defense_items': len(defense_items()),
            'script_sha256': hashlib.sha256(data).hexdigest()}


def apply_native(trigger_mod, bundle=None):
    """Called after normal native providers/scripts have been installed."""
    trigger_mod = Path(trigger_mod)
    base = trigger_mod if trigger_mod.name.lower() == 'base.sc2data' else trigger_mod / 'Base.SC2Data'
    entry = base / 'APRogue.galaxy'
    if not entry.exists():
        entry = base / 'Scripts/APRogue.galaxy'
    if not entry.exists() or entry.read_text('utf-8-sig').count(INCLUDE) != 1:
        raise ValueError('APRogue must register the shared defense helper exactly once')
    source = (Path(bundle) if bundle is not None else BUNDLE) / SCRIPT_NAME
    data = source.read_bytes()
    if data != galaxy_text().encode('utf-8'):
        raise ValueError('Defense native bundle is stale; rebuild its reviewed manifest')
    target = base / 'Scripts' / SCRIPT_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or target.read_bytes() != data:
        target.write_bytes(data)
    return {'script': str(target), 'defense_types': len(defense_types()),
            'sha256': hashlib.sha256(data).hexdigest()}


def install(source, sc2_root):
    """Installer entry point; regular APRogue copying must precede this call."""
    return apply_native(Path(sc2_root) / 'Mods/ArchipelagoTriggers.SC2Mod',
                        Path(source) / 'slay_defense_classification')


def copy_runtime(source, destination):
    """Copy only this module's small runtime resources, without installation."""
    source, destination = Path(source), Path(destination)
    copied = []
    for relative in RUNTIME_RESOURCES:
        data = (source / relative).read_bytes()
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
        copied.append(relative)
    return copied


def install_python(s):
    """Run after ordinary catalog plugins; never creates a new unlock item."""
    if getattr(s, '_defense_classification_installed', False):
        return
    s._defense_classification_installed = True
    s.DEFENSIVE_STRUCTURE_ITEMS = ((set(s.DEFENSIVE_STRUCTURE_ITEMS) | set(defense_items()))
                                  - set(manifest()['nondefense_items']))


def install_generator(namespace):
    """Apply the same item classification to the CLI generator namespace."""
    namespace['DEFENSIVE_STRUCTURE_ITEMS'] = ((set(namespace['DEFENSIVE_STRUCTURE_ITEMS']) | set(defense_items()))
                                             - set(manifest()['nondefense_items']))


if __name__ == '__main__':
    print(json.dumps(build(), ensure_ascii=False))
