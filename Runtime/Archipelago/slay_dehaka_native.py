"""Install the isolated Dehaka tech tree and per-unit native organ modules."""
from pathlib import Path
import json
import re
import xml.etree.ElementTree as E

REUSED_UNITS = frozenset('AP_Primal' + family + suffix
    for family in ('Zergling', 'Roach', 'Hydralisk', 'Igniter', 'Ultralisk')
    for suffix in ('', 'Burrowed'))


GENERIC_UPGRADE_PATCHES = frozenset('AP_BaseZerg' + family for family in (
    'MeleeWeapons', 'MissileWeapons', 'FlyerWeapons', 'GroundArmors', 'FlyerArmors'))
REUSED_MODEL_PATCHES = frozenset('AP_Primal' + family for family in (
    'Zergling', 'Roach', 'Hydralisk', 'Igniter', 'Ultralisk'))
REUSED_ACTOR_MACROS = {'AP_PrimalZergling': 'AP_DH_DuelVisual_0_Macro', 'AP_PrimalRoach': 'AP_DH_DuelVisual_1_Macro', 'AP_PrimalHydralisk': 'AP_DH_DuelVisual_2_Macro', 'AP_PrimalIgniter': 'AP_DH_DuelVisual_3_Macro', 'AP_PrimalUltralisk': 'AP_DH_DuelVisual_4_Macro'}
MAX_MODULE_COPIES = 9
HERO_SHOP_SKILLS = {
    'Consume': ('AP_DH_DehakaConsume', 3, 1),
    'Leap': ('AP_DH_DehakaLeapStomp', 3, 0),
    'Roar': ('AP_DH_DehakaIntimidatingRoar', 3, 0),
    'Breath': ('AP_DH_MammothBreath', 1, 0),
    'Mending': ('AP_DH_DehakaMendingAura', 3, 0),
    'Armor': ('AP_DH_DehakaArmorUpgrade', 1, 0),
    'Detector': ('AP_DH_DehakaDetector', 1, 0),
    'AirAttack': ('AP_DH_DehakaAirAttackUpgrade', 1, 0),
    'Tunnel': ('AP_DH_DehakaDeepTunnel', 1, 0),
}
HERO_SHOP_PASSIVES = {
    'Mending': 'AP_DH_DehakaMendingAuraCaster',
    'Armor': 'AP_DH_DehakaArmorUpgrade1',
    'Detector': 'AP_DH_DehakaDetectorPassive',
    'AirAttack': 'AP_DH_DehakaAirAttackUpgrade',
}
V7_PRIMARY_DAMAGE_OVERLAYS = frozenset((
    'AP_HotSUltraliskKaiserBladesDamage', 'AP_PrimalHydraliskMelee',
    'AP_PrimalIgniterAttackDamage', 'AP_PrimalNeedleSpinesDamage',
    'AP_PrimalRoachDamage', 'AP_PrimalRoachMelee', 'AP_PrimalZergling'))
STARTING_HQ_SOURCES = frozenset(('AP_Hatchery', 'AP_Lair', 'AP_Hive',
                                 'Hatchery', 'Lair', 'Hive'))
PLAYER_PATCH_UNITS = REUSED_UNITS | STARTING_HQ_SOURCES
PRIMAL_LEGACY_ARRAY_CATALOGS = ('APRogueData.xml', 'SlayBugfixes.xml')



def _field(node, name):
    if node.get(name) is not None:
        return node.get(name)
    child = node.find(name)
    return child.get('value') if child is not None else None


def _legacy_module_behavior(link):
    return bool(re.fullmatch(r'AP_DH_G_\d+_(?:[0-9]|1[01])_(?:Buff|WeaponBuff)', link or ''))


def _legacy_module_contract(entries):
    """Frozen v5/v6 grants legacy stacks explicitly; units must not seed them."""
    for (family, identity), node in entries.items():
        if family == 'Unit' and any(_legacy_module_behavior(_field(row, 'Link'))
                                    for row in node.findall('BehaviorArray')):
            raise ValueError('Dehaka unit seeds a dormant legacy module stack: ' + identity)
        if family != 'Behavior' or not re.fullmatch(r'AP_DH_G_\d+_(?:[0-9]|1[01])_Buff', identity):
            continue
        requirement = identity + '_Requirement'
        gate = entries['Requirement', requirement]
        counter = entries['RequirementNode', requirement + '_Count']
        for mode in ('Use', 'Show'):
            row = gate.find("CanBeSuppressed[@index='" + mode + "']")
            if row is None or _field(row, 'value') != '0':
                raise ValueError('Suppressible legacy Dehaka module gate: ' + requirement)
        cheat = counter.find("Flags[@index='TechTreeCheat']")
        if cheat is None or _field(cheat, 'value') != '0':
            raise ValueError('Cheat-counted legacy Dehaka module gate: ' + requirement)


def _information_button_contract(entries):
    """Unit-specific tooltip overrides own the body; catalog faces stay static."""
    for index in range(20):
        for kind in ('Genes', 'Organs'):
            identity = 'AP_DH_Info' + kind + '_' + str(index)
            button = entries['CButton', identity]
            if (button.get('parent') or not _field(button, 'Icon')
                    or _field(button, 'Name') != 'Button/Name/' + identity
                    or _field(button, 'Tooltip') != 'Button/Tooltip/' + identity
                    or button.findall('TooltipAppender')):
                raise ValueError('Dehaka information button lacks static anchors or retains dynamic appenders: ' + identity)


def _hero_shop_contract(entries):
    """Purchases gate execution and automatic passives independently of XP."""
    for short, (ability, ranks, starting) in HERO_SHOP_SKILLS.items():
        upgrade = 'AP_DH_ShopSkill_' + short
        if _field(entries['Upgrade', upgrade], 'MaxLevel') != str(ranks - starting):
            raise ValueError('Wrong Dehaka shop skill ranks: ' + short)
        abil = entries['Abil', ability]
        if (_field(abil, 'Levels') != str(ranks)
                or _field(abil, 'VeterancyLevelMin') != '0'
                or _field(abil, 'VeterancyLevelSkip') != '0'):
            raise ValueError('Dehaka shop skill still uses XP learning: ' + ability)
        if not starting:
            requirement = upgrade + '_Purchased'
            gate = entries['Requirement', requirement]
            for mode in ('Use', 'Show'):
                suppression = gate.find("CanBeSuppressed[@index='" + mode + "']")
                if suppression is None or _field(suppression, 'value') != '0':
                    raise ValueError('Suppressible Dehaka shop purchase gate: ' + short)
            counter = entries['RequirementNode', upgrade + '_Count']
            if (counter.tag != 'CRequirementCountUpgrade'
                    or _field(counter.find('Count'), 'Link') != upgrade
                    or _field(counter.find('Count'), 'State') != 'CompleteOnly'):
                raise ValueError('Wrong Dehaka shop purchase counter: ' + short)
            for cmd in abil.findall('CmdButtonArray'):
                if _field(cmd, 'Requirements') != requirement:
                    raise ValueError('Ungated Dehaka skill command: ' + ability)
            if short in HERO_SHOP_PASSIVES:
                buff = entries['Behavior', HERO_SHOP_PASSIVES[short]]
                if requirement not in {_field(n, 'value') for n in buff.findall('DisableValidatorArray')}:
                    raise ValueError('Ungated automatic Dehaka passive: ' + short)
    if any(n.tag in ('CAbilLearn', 'CAbilResearch') for n in entries.values()):
        raise ValueError('Dehaka native Learn/research ability must be retired')
    for hero in ('AP_DH_DehakaCoop', 'AP_DH_DehakaCoopClone'):
        unit = entries['Unit', hero]
        links = {_field(n, 'Link') for n in unit.findall('BehaviorArray')}
        if set(HERO_SHOP_PASSIVES.values()) & links:
            raise ValueError('Dehaka shop passives must be attached by instance skill sync: ' + hero)
        for button in unit.findall('CardLayouts/LayoutButtons'):
            if (_field(button, 'SubmenuAbilState') == 'AP_DH_DehakaLearn'
                    or (_field(button, 'AbilCmd') or '').startswith('AP_DH_DehakaLearn,')):
                raise ValueError('Dehaka hero still exposes XP skill learning')
        for short in HERO_SHOP_PASSIVES:
            ability = HERO_SHOP_SKILLS[short][0]
            face = ('AP_DH_DehakaAirAttack' if short == 'AirAttack' else ability)
            buttons = [button for button in unit.findall('CardLayouts/LayoutButtons')
                       if _field(button, 'Face') == face]
            if (len(buttons) != 1 or _field(buttons[0], 'Type') != 'AbilCmd'
                    or _field(buttons[0], 'AbilCmd') != ability + ',On'):
                raise ValueError('Dehaka passive display bypasses its skill command: ' + hero + '/' + short)
            abil = entries['Abil', ability]
            command = abil.find("CmdButtonArray[@index='On']")
            ignored = None if command is None else command.find("Flags[@index='IgnoreUser']")
            toggled = abil.find("Flags[@index='ToggledOn']")
            if (ignored is None or _field(ignored, 'value') != '1'
                    or toggled is None or _field(toggled, 'value') != '0'):
                raise ValueError('Dehaka passive presentation must remain a noninteractive On command: ' + short)

    for rank in (1, 2, 3):
        node = entries['RequirementNode', 'AP_DH_ShopSkill_Mending_Rank' + str(rank)]
        operand = node.find("OperandArray[@index='1']")
        if operand is None or _field(operand, 'value') != str(rank):
            raise ValueError('Undefined or wrong Dehaka mending rank constant: ' + str(rank))
        gate = entries['Requirement', 'AP_DH_DehakaMendingAuraLevel' + str(rank)]
        suppression = gate.find("CanBeSuppressed[@index='Use']")
        if suppression is None or _field(suppression, 'value') != '0':
            raise ValueError('Suppressible Dehaka mending rank gate: ' + str(rank))


def _sparse_module_contract(entries, genome):
    """V7 attaches only equipped markers and chosen procs to each live unit."""
    modules = genome['modules']
    if {int(m['native_index']) for m in modules} != set(range(160)):
        raise ValueError('Dehaka sparse native module indices must be exactly0..159')
    if sum(m['kind'] == 'organ' for m in modules) != 100:
        raise ValueError('Dehaka sparse native bundle requires100organs/60genes')
    for module in modules:
        idx = int(module['native_index'])
        marker = entries['Behavior', f'AP_DH_Module_{idx}_Equipped']
        if any(marker.find(field) is not None for field in
               ('Modification', 'DamageResponse', 'PeriodicEffect', 'InitialEffect')):
            raise ValueError('Equipment marker is a stat/proc source: ' + str(idx))
        stacks = '255' if module['kind'] == 'organ' else '1'
        if _field(marker, 'MaxStackCount') != stacks:
            raise ValueError('Wrong sparse equipment marker capacity: ' + str(idx))
        displayed = []
        if module['kind'] == 'organ':
            displayed.append(marker)
        if module['kind'] == 'gene':
            for state in ('Dominant', 'Recessive', 'Dormant'):
                info = entries['Behavior', f'AP_DH_GeneInfo_{idx}_{state}']
                if _field(info, 'MaxStackCount') != '5' or info.find('Modification') is not None:
                    raise ValueError('Invalid gene information marker: ' + str(idx))
                hidden = info.find("InfoFlags[@index='Hidden']")
                if state == 'Dormant':
                    if hidden is None or _field(hidden, 'value') != '1':
                        raise ValueError('Dormant gene must not present an active benefit: ' + str(idx))
                else:
                    displayed.append(info)
        for status in displayed:
            identity = status.get('id')
            hidden = status.find("InfoFlags[@index='Hidden']")
            if (hidden is None or _field(hidden, 'value') != '0'
                    or _field(status, 'Alignment') != 'Positive'
                    or not _field(status, 'InfoIcon')
                    or _field(status, 'Name') != 'Behavior/Name/' + identity
                    or _field(status, 'Tooltip') != 'Behavior/Tooltip/' + identity):
                raise ValueError('Missing native module status presentation: ' + identity)
        if module.get('mechanics'):
            if ('Behavior', f'AP_DH_Proc_{idx}_Active') not in entries:
                raise ValueError('Missing sparse module proc: ' + str(idx))
            if module['kind'] == 'gene' and ('Behavior', f'AP_DH_Proc_{idx}_Half_Active') not in entries:
                raise ValueError('Missing sparse half-expression proc: ' + str(idx))
    for stat, index in (('damage_fraction', 48), ('armor', 49),
                        ('move_fraction', 50), ('attack_fraction', 51), ('life_regen', 52)):
        acc = entries['Accumulator', 'AP_DH_StatCV_' + stat]
        if _field(acc, 'Index') != str(index):
            raise ValueError('Wrong sparse stat custom-value channel: ' + stat)
    stats = entries['Behavior', 'AP_DH_Stats']
    if stats.find('Modification') is None:
        raise ValueError('Missing sparse combined native stat modification')
    reinforcing_genes = {127, 131, 132, 133, 135, 136, 138,
                         147, 148, 149, 150, 151, 152, 154}
    for module in modules:
        idx = int(module['native_index'])
        if idx not in reinforcing_genes:
            continue
        if any(m.get('cooldown', 0) for m in module.get('mechanics', [])):
            raise ValueError('Reinforcing gene regained a temporal cooldown: ' + str(idx))
        for suffix in ('', '_Half'):
            if ('Effect', f'AP_DH_Proc_{idx}{suffix}_Cooldown') in entries:
                raise ValueError('Reinforcing gene retained a native cooldown application: ' + str(idx))
    essence = entries['Behavior', 'AP_DH_DehakaAttEssence']
    if essence.find('Modification') is not None:
        raise ValueError('Essence display must not double the Growth life bonus')
    for bit in range(16):
        row = entries['Behavior', 'AP_DH_EssenceDisplayBit' + str(bit)]
        points = row.find('Modification/AttributeChangeArray')
        if (points is None or points.attrib != {
                'Attribute': 'AP_DH_DehakaAttEssence', 'Points': str(1 << bit)}
                or len(row.find('Modification')) != 1):
            raise ValueError('Invalid pure essence display bit: ' + str(bit))
    charge = entries['Abil', 'AP_DH_DehakaUltraliskCrashingCharge']
    if (_field(charge, 'Effect') != 'AP_DH_Module17_ChargeExecute'
            or _field(charge.find('Cost/Cooldown'), 'TimeUse') != '10'):
        raise ValueError('Charge Tendon must preserve the innate charge and base cooldown')
    reduction = entries['Effect', 'AP_DH_Module17_ChargeCooldownReduction']
    cost = reduction.find('Cost')
    if (cost is None or cost.attrib != {
            'Abil': 'AP_DH_DehakaUltraliskCrashingCharge,Execute',
            'CooldownOperation': 'Add', 'CooldownTimeUse': '-2'}
            or _field(reduction.find('ImpactUnit'), 'Value') != 'Caster'
            or _field(reduction, 'ValidatorArray') != 'AP_DH_Module17_ChargeEquipped'):
        raise ValueError('Charge Tendon reduction is not local and equipment-gated')
    for suffix in ('Broodling', 'Zergling', 'Locust', 'LocustFlying', 'Creeper', 'CreeperFlying',
                   'Healer', 'HealerAir', 'Decoy', 'DecoyAir'):
        unit = entries['Unit', 'AP_DH_ModuleSummon_' + suffix]
        links = {_field(n, 'Link') for n in unit.findall('BehaviorArray')}
        if 'AP_DH_ModuleSummon_NoPropagation' not in links:
            raise ValueError('Summon can enter host initialization at birth: ' + suffix)
        if any((link or '').startswith(('AP_DH_G_', 'AP_DH_Module_')) for link in links):
            raise ValueError('Summon inherited equipment or genes: ' + suffix)


def _module_contract(entries, catalog, genome):
    """Check the actual target and requirement gate, including future summons."""
    rows = [row for row in catalog['units']
            if (row.get('evolution_target') or row.get('starting_roster'))
            and row.get('catalog_id', row.get('id')) in genome['unit_profiles']]
    indices = [int(row['native_index']) for row in rows]
    if len(set(indices)) != len(indices):
        raise ValueError('Duplicate Dehaka evolution target index')
    targets = {str(row['native_index']): row.get('catalog_id', row['id']) for row in rows}
    if catalog.get('module_targets', targets) != targets:
        raise ValueError('Dehaka native module targets disagree with launcher metadata')
    for row in rows:
        ident = row.get('catalog_id', row['id'])
        forms = [ident] + [ident + suffix for suffix in ('Burrowed', 'Rooted', 'Uprooted', 'FightMorph')
                           if ('Unit', ident + suffix) in entries]
        for form in forms:
            unit = entries.get(('Unit', form))
            if unit is None:
                raise ValueError('Missing Dehaka evolution unit: ' + form)
            links = {_field(node, 'Link') for node in unit.findall('BehaviorArray')}
            for module in genome['modules']:
                upgrade = f"AP_DH_G_{row['native_index']}_{module['native_index']}"
                buff = upgrade + '_Buff'
                disabled = buff + '_Disabled'
                requirement = buff + '_Requirement'
                count = requirement + '_Count'
                try:
                    behavior = entries['Behavior', buff]
                    validator = entries['Validator', disabled]
                    req = entries['Requirement', requirement]
                    counter = entries['RequirementNode', count]
                    valid = (buff not in links
                             and any(_field(node, 'value') == disabled for node in behavior.findall('DisableValidatorArray'))
                             and validator.tag == 'CValidatorPlayerRequirement'
                             and _field(validator, 'Find') == '1'
                             and _field(validator, 'Value') == requirement
                             and any(_field(node, 'Link') == count for node in req.findall('NodeArray'))
                             and counter.tag == 'CRequirementCountUpgrade'
                             and _field(counter.find('Count'), 'Link') == upgrade
                             and _field(counter.find('Count'), 'State') == 'CompleteOnly')
                except (KeyError, AttributeError):
                    valid = False
                if not valid:
                    raise ValueError('Broken Dehaka native module gate: ' + form + ' / ' + upgrade)
                if (_field(entries['Upgrade', upgrade], 'MaxLevel') != str(MAX_MODULE_COPIES)
                        or _field(behavior, 'MaxStackCount') != str(MAX_MODULE_COPIES)
                        or _field(behavior, 'MaxStackCountPerCaster') != str(MAX_MODULE_COPIES)):
                    raise ValueError('Dehaka module copies are not native stacks: ' + upgrade)
                if int(module['native_index']) == 11:
                    weapon_buff = upgrade + '_WeaponBuff'
                    weapon_behavior = entries.get(('Behavior', weapon_buff))
                    if (weapon_buff in links or weapon_behavior is None
                            or _field(weapon_behavior, 'MaxStackCount') != '1'
                            or behavior.find('Modification/WeaponArray') is not None
                            or weapon_behavior.find('Modification/WeaponArray') is not None
                            # Native PeriodCount=0 means zero executions.
                            # Leave it omitted for the inherited unlimited timer.
                            or weapon_behavior.find('PeriodCount') is not None
                            or _field(weapon_behavior, 'Period') != '1.6'
                            or _field(weapon_behavior, 'PeriodicEffect') != 'AP_DH_SpineGraftAcquireSearch'):
                        raise ValueError('Graft must use one autonomous native firing timer: ' + form)
    for old, new in catalog.get('loadout_migrations', {}).items():
        old_unit = entries.get(('Unit', old))
        if old_unit is None or new not in targets.values():
            raise ValueError('Invalid Dehaka leader migration: ' + old)
        if any((_field(node, 'Link') or '').startswith('AP_DH_G_')
               for node in old_unit.findall('BehaviorArray')):
            raise ValueError('Leader modules still attached to a retired nest target: ' + old)


def _v7_xml_encoding_contract(filename, content):
    """Keep V7 catalog declarations portable across the engine's XML readers."""
    if not filename.startswith('DehakaModulesV7') or not filename.endswith('.xml'):
        return
    declaration = content.partition(b'?>')[0]
    if not re.fullmatch(br"<\?xml\s+version=['\"]1\.0['\"]\s+encoding=['\"]utf-8['\"]\s*", declaration):
        raise ValueError('V7 catalogs require a canonical UTF-8 XML declaration: ' + filename)


def native_files(source):
    from slay_scavengers import _catalog_family
    source = Path(source)
    root = source / 'slay_dehaka/native'
    if not root.is_dir():
        raise ValueError('Missing Dehaka native bundle: ' + str(root))
    result, objects, entries, file_names = {}, {}, {}, set()
    for file in sorted(root.rglob('*')):
        if not file.is_file():
            continue
        rel = file.relative_to(root)
        if rel.parts[0] not in ('Base.SC2Data', 'Base.SC2Assets'):
            continue
        if rel.as_posix() == 'Base.SC2Data/GameData.xml':
            continue
        catalog = rel.parts[:2] == ('Base.SC2Data', 'GameData') and file.suffix == '.xml'
        if catalog:
            rel = Path('Base.SC2Data/GameData/Dehaka') / Path(*rel.parts[2:])
        content = file.read_bytes()
        if catalog:
            _v7_xml_encoding_contract(file.name, content)
            doc = E.fromstring(content)
            if doc.tag != 'Catalog' or not len(doc):
                raise ValueError('Empty or invalid Dehaka catalog: ' + str(file))
            for node in doc:
                identity = node.get('id')
                if not identity:
                    continue
                family = ('Texture' if node.tag.startswith('CTexture') else
                          'Accumulator' if node.tag.startswith('CAccumulator') else
                          _catalog_family(node.tag))
                if not identity.startswith('AP_DH_'):
                    if family == 'Unit' and identity in REUSED_UNITS:
                        allowed_fields = ('AbilArray', 'BehaviorArray', 'CardLayouts')
                    elif family == 'Unit' and identity in STARTING_HQ_SOURCES:
                        allowed_fields = ('AbilArray',)
                        if (len(node) != 1 or node[0].tag != 'AbilArray'
                                or node[0].attrib != {'Link': 'AP_DH_StartingHQMorph'}):
                            raise ValueError('Starting HQ overlay must only attach its native morph: ' + identity)
                    elif family == 'Upgrade' and identity in GENERIC_UPGRADE_PATCHES:
                        allowed_fields = ('EffectArray', 'AffectedUnitArray')
                        for effect in node.findall('EffectArray'):
                            reference = _field(effect, 'Reference') or ''
                            if not reference.startswith(('Effect,AP_DH_', 'Unit,AP_DH_', 'Weapon,AP_DH_')):
                                raise ValueError('Generic upgrade patch escapes native Dehaka objects: ' + reference)
                    elif family == 'Effect' and identity in V7_PRIMARY_DAMAGE_OVERLAYS:
                        allowed_fields = ('Flags',)
                        if (node.tag != 'CEffectDamage' or len(node) != 1
                                or node[0].tag != 'Flags'
                                or node[0].attrib != {'index': 'Impact', 'value': '1'}):
                            raise ValueError('Primary weapon overlay may only mark Impact: ' + identity)
                    elif family == 'Validator' and identity in ('IsHatchery', 'AP_IsLarvaSpawner'):
                        allowed_fields = ('CombineArray',)
                        if (node.tag != 'CValidatorCombine' or len(node) != 1
                                or node[0].attrib != {'value': 'AP_DH_IsRootedHQ'}):
                            raise ValueError('Larva validator overlay escapes rooted primal HQ: ' + identity)
                    elif family == 'Actor' and identity in REUSED_ACTOR_MACROS:
                        allowed_fields = ('Macros',)
                        expected_macros = {REUSED_ACTOR_MACROS[identity], 'AP_DH_SpineGraftLifecycle'}
                        if (node.tag != 'CActorUnit' or len(node) != 2
                                or any(row.tag != 'Macros' or set(row.attrib) != {'value'} for row in node)
                                or {_field(row, 'value') for row in node} != expected_macros):
                            raise ValueError('Public primal actor patch must append exactly its duel and spine lifecycle macros: ' + identity)
                    elif family == 'Model' and identity in REUSED_MODEL_PATCHES:
                        allowed_fields = ('Model', 'AttachProps')
                        model = _field(node, 'Model') or ''
                        if not model.replace(chr(92), '/').startswith('AP_DH_/SpineGraftHosts/'):
                            raise ValueError('Unbounded primal model path: ' + model)
                        head_props = node.findall('AttachProps')
                        if (len(head_props) != 1
                                or head_props[0].attrib != {'Id': 'Ref_Head Top'}
                                or len(head_props[0]) != 1
                                or head_props[0][0].tag != 'Keys'
                                or head_props[0][0].attrib != {'index': 'CustomA', 'value': '0'}):
                            raise ValueError('Unbounded primal head attachment mapping: ' + identity)
                    else:
                        raise ValueError('Unbounded Dehaka object ID: ' + identity)
                    if node.attrib != {'id': identity} or any(n.tag not in allowed_fields for n in node):
                        raise ValueError('Existing primal patch exceeds its allowed fields: ' + identity)
                key = family, identity
                if key in objects:
                    raise ValueError('Duplicate Dehaka object: ' + repr((key, objects[key], str(rel))))
                objects[key] = str(rel)
                entries[key] = node
        folded = rel.as_posix().casefold()
        if folded in file_names:
            raise ValueError('Duplicate Dehaka file: ' + str(rel))
        file_names.add(folded)
        result[rel.as_posix()] = content
    required = {('Unit', 'AP_DH_DehakaCoop'), ('Upgrade', 'AP_DH_CommanderEnabled'),
                ('Actor', 'AP_DH_HQActorEnsure'), ('Effect', 'AP_DH_HQActorEnsureEffect'),
                ('Behavior', 'AP_DH_PrimalElite'), ('Effect', 'AP_DH_PrimalDuelComplete'),
                ('Abil', 'AP_DH_StartingHQMorph'),
                ('Effect', 'AP_DH_SpineGraftAcquireSearch'),
                ('Effect', 'AP_DH_SpineGraftStrikeDelay'),
                ('Validator', 'AP_DH_SpineGraftHostActive'),
                ('Validator', 'AP_DH_SpineGraftCurrentlyEquipped')}
    required.update(('Validator', 'AP_DH_SpineGraftNot' + state)
                    for state in ('AttackSuppressed', 'CombatSuppressed', 'Paused',
                                  'InsideTransport', 'InsideMagazine'))
    genome = json.loads((source / 'slay_dehaka_genetics.json').read_text('utf-8'))
    catalog = json.loads((source / 'slay_dehaka/catalog.json').read_text('utf-8'))
    indices = {int(row['native_index']) for row in catalog['units']
               if (row.get('evolution_target') or row.get('starting_roster'))
               and row.get('catalog_id', row.get('id')) in genome['unit_profiles']}
    sparse = int(genome.get('native_bridge', {}).get('version', 0)) >= 7
    if not sparse:
        required.update(('Upgrade', f"AP_DH_G_{i}_{module['native_index']}")
                        for i in indices for module in genome['modules'])
    if missing := required - objects.keys():
        raise ValueError('Incomplete Dehaka native module bundle: ' + repr(sorted(missing)))
    _hero_shop_contract(entries)
    _legacy_module_contract(entries)
    _information_button_contract(entries)
    if sparse:
        _sparse_module_contract(entries, genome)
    else:
        _module_contract(entries, catalog, genome)
    if ('Actor', 'AP_DH_StartingHatcheryActorCleanup') in entries:
        raise ValueError('Unsafe delayed HQ actor cleanup is forbidden')
    # Shared units are authored in Player's standard UnitData.xml. Apply their
    # additions in those actual nodes, as the existing Iron Nest installer does.
    # Keep only private definitions in the later, explicitly included catalogs.
    for relative, content in list(result.items()):
        if not relative.startswith('Base.SC2Data/GameData/') or not relative.endswith('.xml'):
            continue
        document = E.fromstring(content)
        shared = [node for node in document
                  if node.tag == 'CUnit' and node.get('id') in PLAYER_PATCH_UNITS]
        if not shared:
            continue
        for node in shared:
            document.remove(node)
        if len(document):
            E.indent(document, space='    ')
            result[relative] = E.tostring(document, encoding='utf-8', xml_declaration=True)
        else:
            del result[relative]
    return result


def _legacy_primal_arrays(source):
    """Stable authored sources, even after prior installed overlays were stripped."""
    result = {}
    for filename in PRIMAL_LEGACY_ARRAY_CATALOGS:
        rows = {}
        for node in E.parse(Path(source) / filename).getroot():
            identity = node.get('id')
            if node.tag == 'CUnit' and identity in REUSED_UNITS:
                if identity in rows:
                    raise ValueError('Duplicate legacy primal provider: ' + filename + '/' + identity)
                patch = E.Element('CUnit', id=identity)
                for child in node:
                    if child.tag in ('AbilArray', 'BehaviorArray', 'CardLayouts'):
                        patch.append(E.fromstring(E.tostring(child)))
                rows[identity] = patch
        result[filename] = rows
    if set(result['APRogueData.xml']) != REUSED_UNITS:
        raise ValueError('Incomplete original primal command-card providers')
    return result


def trigger_primal_files(source, trigger_mod):
    """Retain scalar balance fixes, move only ten shared units' array providers."""
    from slay_scavengers import _same_catalog_node
    legacy = _legacy_primal_arrays(source)
    result = {}
    for filename in PRIMAL_LEGACY_ARRAY_CATALOGS:
        relative = 'Base.SC2Data/GameData/' + filename
        document = E.parse(Path(trigger_mod) / relative,
                           parser=E.XMLParser(target=E.TreeBuilder(insert_comments=True)))
        for node in list(document.getroot()):
            identity = node.get('id')
            if node.tag != 'CUnit' or identity not in REUSED_UNITS:
                continue
            arrays = [child for child in node if child.tag in ('AbilArray', 'BehaviorArray', 'CardLayouts')]
            if arrays:
                expected = list(legacy[filename].get(identity, ()))
                if len(arrays) != len(expected) or not all(_same_catalog_node(a, b) for a, b in zip(arrays, expected)):
                    raise ValueError('Unexpected installed primal array provider: ' + filename + '/' + identity)
                for child in arrays:
                    node.remove(child)
            if not len(node) and node.attrib == {'id': identity}:
                document.getroot().remove(node)
        E.indent(document, space='    ')
        result[relative] = E.tostring(document.getroot(), encoding='utf-8', xml_declaration=True)
    return result


def player_unit_files(source, player_mod):
    """Materialize bounded Dehaka additions inside the original Player units."""
    from copy import deepcopy
    from slay_scavengers import _same_catalog_node

    def merge(target, patch):
        for child in patch:
            candidates = target.findall(child.tag)
            index = child.get('index')
            current = None
            if index is not None:
                current = next((node for node in candidates if node.get('index') == index), None)
                if current is None and index.isdigit() and all(node.get('index') is None for node in candidates):
                    position = int(index)
                    current = candidates[position] if position < len(candidates) else None
            elif child.tag in ('AbilArray', 'BehaviorArray', 'LayoutButtons'):
                same = any(_same_catalog_node(node, child) for node in candidates)
                if child.tag in ('AbilArray', 'BehaviorArray'):
                    same = any(_field(node, 'Link') == _field(child, 'Link') for node in candidates)
                if not same:
                    target.append(deepcopy(child))
                continue
            elif candidates:
                current = candidates[0]
            if current is None:
                target.append(deepcopy(child))
            elif child.get('removed') == '1':
                # Keep authored removal markers in the actual object. Removing
                # them would make a repeat installation address different rows.
                position = list(target).index(current)
                target.remove(current)
                target.insert(position, deepcopy(child))
            else:
                current.attrib.update(child.attrib)
                merge(current, child)
    source, player_mod = Path(source), Path(player_mod)
    legacy = _legacy_primal_arrays(source)
    relative = 'Base.SC2Data/GameData/UnitData.xml'
    path = player_mod / relative
    parser = E.XMLParser(target=E.TreeBuilder(insert_comments=True))
    document = E.parse(path, parser=parser)
    units = {node.get('id'): node for node in document.getroot() if node.tag == 'CUnit'}
    patches = {}
    for filename in ('DehakaExistingUnitData.xml', 'DehakaRuntimeTransitionData.xml'):
        patch_doc = E.parse(source / 'slay_dehaka/native/Base.SC2Data/GameData' / filename)
        for patch in patch_doc.getroot():
            identity = patch.get('id')
            if patch.tag == 'CUnit' and identity in PLAYER_PATCH_UNITS:
                if identity in patches:
                    raise ValueError('Duplicate Player Dehaka unit patch: ' + identity)
                patches[identity] = patch
    if set(patches) != PLAYER_PATCH_UNITS:
        raise ValueError('Incomplete Player Dehaka unit patches')
    for identity, patch in patches.items():
        unit = units.get(identity)
        if unit is None:
            if identity.startswith('AP_'):
                raise ValueError('Missing original Player unit: ' + identity)
            # The three vanilla sources are supplied by the active official
            # dependency; only their hidden morph ability is added locally.
            unit = E.SubElement(document.getroot(), 'CUnit', id=identity)
        if identity not in REUSED_UNITS:
            merge(unit, patch)
            continue
        # The previous Rogue primal evolution overlays use explicit array
        # slots. Materialize them before attaching Dehaka, otherwise Blink,
        # mergeable and the old passive card replace the new native entries.
        for tag in ('AbilArray', 'BehaviorArray'):
            owned_links = {_field(child, 'Link') for child in patch.findall(tag)}
            for child in list(unit.findall(tag)):
                if (_field(child, 'Link') in owned_links
                        or (tag == 'BehaviorArray' and _legacy_module_behavior(_field(child, 'Link')))):
                    unit.remove(child)
            for position, child in enumerate(unit.findall(tag)):
                child.set('index', str(position))
        legacy_main = legacy['APRogueData.xml'][identity].find("CardLayouts[@index='0']")
        if legacy_main is None:
            raise ValueError('Missing original complete primal main card: ' + identity)
        original_main = unit.find("CardLayouts[@index='0']")
        if original_main is not None:
            unit.remove(original_main)
        unit.append(deepcopy(legacy_main))
        for filename in PRIMAL_LEGACY_ARRAY_CATALOGS:
            original = legacy[filename].get(identity)
            if original is not None:
                merge(unit, original)
        main_patch = patch.find("CardLayouts[@index='0']")
        traits_patch = patch.find("CardLayouts[@index='6']")
        if main_patch is None or traits_patch is None or _field(traits_patch, 'CardId') != 'DHPT':
            raise ValueError('Missing managed primal command-card source: ' + identity)
        main = unit.find("CardLayouts[@index='0']")
        if main is None:
            raise ValueError('Missing original primal main card: ' + identity)
        passive_faces = {_field(row, 'Face') for row in traits_patch.findall('LayoutButtons')
                         if _field(row, 'Type') == 'Passive'}
        new_faces = {_field(row, 'Face') for row in main_patch.findall('LayoutButtons')
                     if row.get('removed') != '1'}
        removed_indices = {row.get('index') for row in main_patch.findall('LayoutButtons')
                           if row.get('removed') == '1'}
        # These are complete original CUnit nodes, not inheritance overlays.
        # Delete moved passive rows and old managed tombstones physically. A
        # tombstone followed by an implicit row can leave that row deleted.
        for row in list(main.findall('LayoutButtons')):
            face = _field(row, 'Face')
            if ((row.get('removed') == '1' and row.get('index') in removed_indices)
                    or (face in passive_faces and _field(row, 'Type') == 'Passive')
                    or face in new_faces):
                main.remove(row)
        for row in main_patch.findall('LayoutButtons'):
            if row.get('removed') != '1':
                main.append(deepcopy(row))
        for position, row in enumerate(main.findall('LayoutButtons')):
            if row.get('removed') == '1':
                raise ValueError('Unexpected unmanaged primal card tombstone: ' + identity)
            row.set('index', str(position))
        # DHPT is an entirely owned page. Rebuild it from its source instead of
        # merging old sparse indices into a previously normalized page.
        previous = unit.find("CardLayouts[@index='6']")
        if previous is not None:
            if _field(previous, 'CardId') != 'DHPT':
                raise ValueError('Primal traits page collides with an original card: ' + identity)
            unit.remove(previous)
        traits = deepcopy(traits_patch)
        for position, row in enumerate(traits.findall('LayoutButtons')):
            row.set('index', str(position))
        fields = E.Element('CUnit', id=identity)
        for child in patch:
            if child.tag != 'CardLayouts':
                fields.append(deepcopy(child))
        merge(unit, fields)
        unit.append(traits)
        # One complete final object has one stable dense array for each field.
        # This also makes regeneration of the legacy source overlays idempotent.
        for tag in ('AbilArray', 'BehaviorArray'):
            rows = list(unit.findall(tag))
            for position, child in enumerate(rows):
                child.set('index', str(position))
                unit.remove(child)
            unit.extend(rows)
        for index in ('0', '6'):
            card = unit.find("CardLayouts[@index='" + index + "']")
            unit.remove(card)
            unit.append(card)
    E.indent(document, space='    ')
    return {relative: E.tostring(document.getroot(), encoding='utf-8', xml_declaration=True)}


def _localization(root, locale):
    tables = {'GameStrings.txt': {}, 'GameHotkeys.txt': {}, 'ObjectStrings.txt': {}}
    manifest = root / 'strings.json'
    if manifest.is_file():
        tables['GameStrings.txt'].update(json.loads(manifest.read_text('utf-8')).get(locale, {}))
    for file in sorted((root / f'{locale}.SC2Data/LocalizedData').glob('*.txt')):
        table = tables[file.name] if file.name in tables else tables['GameStrings.txt']
        for line in file.read_text('utf-8-sig').splitlines():
            key, sep, value = line.partition('=')
            if sep:
                if key in table and table[key] != value:
                    raise ValueError('Conflicting Dehaka locale anchor: ' + key)
                table[key] = value
    for key in list(tables['GameStrings.txt']):
        if key.startswith('Button/Hotkey/'):
            tables['GameHotkeys.txt'][key] = tables['GameStrings.txt'].pop(key)
    return tables


def install_native(source, player_mod, trigger_mod):
    from slay_scavengers import _write
    from slay_boss_native import _merge
    source, player_mod, trigger_mod = Path(source), Path(player_mod), Path(trigger_mod)
    files = native_files(source)
    trigger_files = trigger_primal_files(source, trigger_mod)
    player_files = player_unit_files(source, player_mod)
    locales = {locale: _localization(source / 'slay_dehaka/native', locale) for locale in ('enUS', 'zhCN')}
    path = trigger_mod / 'Base.SC2Data/GameData.xml'
    doc = E.parse(path)
    # The confirmed Needler uses a direct native strike. Its former ordinary
    # crawler missile catalog is no longer loaded; leave old archive members
    # physically intact so prior packages remain recoverable.
    obsolete_catalogs = {'GameData/Dehaka/DehakaSpineMissileUnitData.xml',
                         'GameData/Dehaka/DehakaExistingUnitData.xml'}
    for entry in list(doc.getroot()):
        if entry.get('path') in obsolete_catalogs:
            doc.getroot().remove(entry)
    for rel, content in files.items():
        target = trigger_mod / rel
        if rel.startswith('Base.SC2Assets/') and target.is_file() and target.read_bytes() != content:
            raise ValueError('Refusing to replace an unrelated native Dehaka asset: ' + rel)
        if rel.startswith('Base.SC2Data/GameData/') and rel.endswith('.xml'):
            name = rel.removeprefix('Base.SC2Data/')
            if not any(node.get('path') == name for node in doc.getroot()):
                E.SubElement(doc.getroot(), 'Catalog', path=name)
    # Resolve the reviewed v7 information parents before their child buttons.
    # Preserve the relative order of every other registered catalog.
    registered = list(doc.getroot())
    info_parent = next((node for node in registered
                        if node.get('path', '').casefold() ==
                        'gamedata/dehaka/dehakamodulesv7informationdata.xml'), None)
    info_child = next((node for node in registered
                       if node.get('path', '').casefold() ==
                       'gamedata/dehaka/dehakainformationdata.xml'), None)
    if (info_parent is not None and info_child is not None
            and registered.index(info_parent) > registered.index(info_child)):
        doc.getroot().remove(info_parent)
        doc.getroot().insert(list(doc.getroot()).index(info_child), info_parent)
    for rel, content in files.items():
        _write(trigger_mod / rel, content)
    for rel, content in player_files.items():
        _write(player_mod / rel, content)
    for rel, content in trigger_files.items():
        _write(trigger_mod / rel, content)
    E.indent(doc, space='    ')
    _write(path, E.tostring(doc.getroot(), encoding='utf-8', xml_declaration=True))
    # Merge existing layout registrations so this additional native panel does
    # not replace the Player mod's command/status interfaces.
    layout_names = [rel.removeprefix('Base.SC2Data/') for rel in files
                    if rel.startswith('Base.SC2Data/UI/Layout/') and rel.endswith('.SC2Layout')]
    if layout_names:
        index_path = trigger_mod / 'Base.SC2Data/UI/Layout/DescIndex.SC2Layout'
        desc = E.Element('Desc')
        for candidate in (Path(player_mod) / 'Base.SC2Data/UI/Layout/DescIndex.SC2Layout', index_path):
            if candidate.is_file():
                previous = E.parse(candidate).getroot()
                for entry in previous:
                    if not any(node.attrib == entry.attrib and node.tag == entry.tag for node in desc):
                        desc.append(E.fromstring(E.tostring(entry)))
        for name in layout_names:
            if not any(node.get('path', '').casefold() == name.casefold() for node in desc):
                E.SubElement(desc, 'Include', path=name)
        E.indent(desc, space='    ')
        _write(index_path, E.tostring(desc, encoding='utf-8', xml_declaration=True))
    for locale, tables in locales.items():
        localized = trigger_mod / f'{locale}.SC2Data/LocalizedData'
        for filename, rows in tables.items():
            if rows:
                _merge(localized / filename, rows)
