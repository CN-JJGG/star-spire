"""Materialize project parents while preserving active native actor interfaces.

Keeping a shared parent after writing its arrays can duplicate appended events,
and inherited links otherwise bypass namespace rewriting. Anonymous Core class
defaults still apply through the engine class and are audited separately.
"""
from pathlib import Path
from functools import lru_cache
import sys,json,copy
from lxml import etree as E
sys.path.insert(0,str(Path(__file__).resolve().parent))
from import_native import MODULE,NATIVE,EVIDENCE,TypedRewrite,official_catalog,family,merge,atom,dump

# These active Core/Liberty interfaces declare Action effect tokens and their
# runtime creation/impact lifecycle. Keep concrete children as native children;
# copying the defaults and detaching them loses the actual template interface.
NATIVE_ACTION_PARENTS={'GenericAttack','MarauderAttackBase','GenericAttackBase',
                       'AoESplashShieldHitter','AoEAttackBase','AoEAttackShieldHitter'}
NATIVE_UNIT_PARENTS={'GenericUnitBase','GenericUnitMinimal','GenericUnitStandard','GenericUnitSelectable'}
NATIVE_MISSILE_PARENTS={'GenericAttackMissile'}
PRIMARY_UNIT_ACTORS={'AP_SH_InfestedGoliath','AP_SH_InfestedReaper'}

def preserve_native_actor_interface(node):
    parent=node.get('parent')
    if node.tag=='CActorMissile' and node.get('id') in PRIMARY_UNIT_ACTORS and parent=='GenericUnitBase':
        # These source rows present real non-projectile CUnits. Detaching their
        # Unit parent leaves a Missile runtime type without the Unit contract.
        node.tag='CActorUnit'
    return ((node.tag=='CActorAction' and parent in NATIVE_ACTION_PARENTS)
            or (node.tag=='CActorUnit' and parent in NATIVE_UNIT_PARENTS)
            or (node.tag=='CActorMissile' and parent in NATIVE_MISSILE_PARENTS))

def main():
    gd=NATIVE/'Base.SC2Data/GameData';docs={p:E.parse(str(p)) for p in gd.glob('*.xml')}
    native={(family(x.tag),x.get('id')):x for t in docs.values() for x in t.getroot() if isinstance(x.tag,str) and x.get('id')}
    official={**official_catalog(True),**official_catalog()};rows={**{k:v[0] for k,v in official.items()},**native}
    @lru_cache(None)
    def effective(f,id):
        raw=rows.get((f,id))
        if raw is None:return None
        p=effective(f,raw.get('parent')) if raw.get('parent') and raw.get('parent')!=id else None
        x=merge(p,raw) if p is not None else copy.deepcopy(raw)
        x.tag=raw.tag;return x
    mapping=json.loads((MODULE/'catalog-id-map.json').read_text('utf-8'));rewrite=TypedRewrite(mapping['catalogs'],{});changed=[]
    for path,t in docs.items():
        for old in list(t.getroot()):
            if not isinstance(old.tag,str) or not old.get('id') or not old.get('parent'):continue
            if preserve_native_actor_interface(old):continue
            x=copy.deepcopy(effective(family(old.tag),old.get('id')));parent=x.attrib.pop('parent',None)
            for a in list(x.attrib):
                if a.lower() in {'default','defaultclass'}:del x.attrib[a]
            rewrite.node(x,x.tag,family(x.tag));pos=list(t.getroot()).index(old);t.getroot().remove(old);t.getroot().insert(pos,x)
            changed.append({'family':family(x.tag),'id':x.get('id'),'detached_parent':parent,'child_fields_before':len(old),'effective_fields_after':len(x)})
        atom(path,E.tostring(t,encoding='utf-8',xml_declaration=True,pretty_print=True))
    out=EVIDENCE/'materialized-private-parents.json';prior=json.loads(out.read_text('utf-8')) if out.exists() else []
    dump(out,prior+changed)
    print(json.dumps({'parents_materialized_and_detached':len(changed)}))

if __name__=='__main__':main()
