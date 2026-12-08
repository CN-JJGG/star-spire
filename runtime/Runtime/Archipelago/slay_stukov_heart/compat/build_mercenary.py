"""Adapt proven existing mercenary upgrades to the reviewed source contracts."""
from pathlib import Path
import json
import xml.etree.ElementTree as E

HERE=Path(__file__).resolve().parent
FEATURE=HERE.parent
j=json.loads((HERE/'compatibility.json').read_text('utf-8'))
evidence=json.loads((FEATURE/'integration/mercenary-global-upgrades.json').read_text('utf-8'))
cat=E.Element('Catalog');nodes={};placeholders=[];policy=[]
def effect(up,reference,operation,value):
    if up not in nodes:nodes[up]=E.SubElement(cat,'CUpgrade',id=up)
    E.SubElement(nodes[up],'EffectArray',Operation=operation,Reference=reference,Value=str(value))

contracts=list(j['mercenaries'].values())
source=[r for r in contracts if not r['single_stock']]
elite=[r for r in contracts if r['single_stock']]
for r in source:
    base='InfoArray['+r['slot']+']'
    extra=len(r['base_units'])
    placeholders.append(dict(ability=r['ability'],slot=r['slot'],index=extra,base_units=r['base_units']))
    effect('AP_CellDivision','Abil,'+r['ability']+','+base+'.Unit['+str(extra)+']','Set',r['unit'])
    for field in ('CountMax','CountStart','CountUse'):
        effect('AP_UnrestrictedMutation','Abil,'+r['ability']+','+base+'.Charge.'+field,'Set',0)
    effect('AP_EvolutionaryLeapLevel1','Abil,'+r['ability']+','+base+'.Cooldown.TimeStart','Divide',2)
for u in j['mercenary_predicate']['units']:
    effect('AP_SelfSufficient','Unit,'+u+',Food','Set',0)
for name,row in evidence['ap_general_items'].items():
    if any(up in nodes for up in row['native_upgrades']):
        policy.append(dict(item=name,upgrades=row['native_upgrades'],disposition='retain_native',source_contracts=len(source),elite_contracts=len(elite) if 'AP_SelfSufficient' in row['native_upgrades'] else 0,
            reason='Self-Sufficient retains zero supply on every reviewed mercenary form. Cell Division appends one actual source soldier after the full native squad. Unrestricted Mutation removes finite charge limits and Evolutionary Leap halves initial delay on the eight normal source contracts only. The three single-stock elites retain one-per-mission stock and no replenishment; no extra unit or stock/cooldown change is applied to them.'))
    else:
        policy.append(dict(item=name,upgrades=row['native_upgrades'],disposition='reject_for_source_zerg_contracts',reason='Actual AP definitions and dispatchers target AP_SummonMercenaries or the INFANTRY/VEHICLE/STARSHIP Terran cooldown registry. These source products belong to the existing Zerg contract system. Their native eight-contract timing and separate single-stock elite ability are not converted into the Terran registry.'))
for name,row in evidence['local_packed_items'].items():
    policy.append(dict(item=name,disposition='reuse_existing_runtime',slot=row['slot'],field=row['packed_field'],
        reason='The exact reviewed mercenary predicate is ORed into APRG_IsMercenaryUnitType. Existing unit HP, damage, armor, regeneration, range, spotter and support-crew consumers run unchanged. Affordable costs share the original field-scaling helper and its idempotence key; an explicit source list bypasses catalog sweep size limits. Repeat Contractor excludes the single-stock elite recruitment ability and never adds inventory.'))

code=['// Explicit source list supplements the existing bounded AP sweep.',
      'void APSH_CompatMercenaryCatalog(int player) {','    int stacks;','    int i;','    fixed factor;',
      '    if (player < 1 || player >= 16) { return; }',
      '    stacks = APRG_MercenaryUpgradeStacks(4);','    if (stacks <= 0) { return; }',
      '    factor = 1.0;','    i = 0;','    while (i < stacks) { factor = factor * 0.5; i = i + 1; }']
for unit in j['mercenary_predicate']['units']:
    code.append('    APRG_ScaleMercenaryUnitCost(player, "'+unit+'", factor);')
for row in contracts:
    ordinal=int(row['slot'].removeprefix('Train'))-1
    for resource in (0,1):
        code.append('    APRG_ScaleMercenaryAbilityResourceField(player, "'+row['ability']+'", "InfoArray['+str(ordinal)+'].Resource['+str(resource)+']", factor);')
code.append('}')
path=HERE/'Base.SC2Data/Scripts/SlayStukovMercenaryCompat.galaxy'
path.parent.mkdir(parents=True,exist_ok=True);path.write_text('\n'.join(code)+'\n','utf-8')
E.indent(cat,space='    ')
E.ElementTree(cat).write(HERE/'Base.SC2Data/CompatDefinitions/SlayStukovMercenaryCompat.xml',encoding='utf-8',xml_declaration=True)
out=dict(schema_version=1,evidence='../integration/mercenary-global-upgrades.json',contracts=contracts,units=j['mercenary_predicate']['units'],placeholder_slots=placeholders,policy=policy,
    required_root_hooks=[dict(function='APRG_IsMercenaryUnitType',at_start='if (APSH_CompatIsMercenary(unitType)) { return true; }'),
        dict(function='APRG_ApplyRepeatContractorCooldowns',after='abilityType = CatalogEntryGet(c_gameCatalogAbil, i);',append='if (APSH_CompatIsSingleStockMercAbility(abilityType)) { continue; }'),
        dict(function='APRG_ScaleMercenaryAbilityResourceField',required='Add a DataTable bool guard keyed exactly by player, abilityType and numeric canonical field before scaling; mark after a successful positive-field scale. This helper is shared by the original sweep and explicit source fallback.'),
        dict(function='APRG_ApplyMercenaryRecruitCatalog',before='g_aprgMercenaryCatalogApplied = true;',append='APSH_CompatMercenaryCatalog(player);')],
    cost_key='APRG_AffordableMercAbility_{player}_{abilityType}_{field}',
    single_stock_policy='The three new elites do not receive extra units, charge changes, initial-delay/replenishment changes or Repeat Contractor. They retain combat local perks, affordable purchase cost and the actual Self-Sufficient zero-food effect.')
(HERE/'mercenary-compatibility.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps(dict(contracts=len(contracts),forms=len(out['units']),source_contracts=len(source),single_stock_contracts=len(elite),native_upgrades=len(nodes),policies=len(policy))))
