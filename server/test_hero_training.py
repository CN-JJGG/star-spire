import unittest
from types import SimpleNamespace
from unittest.mock import patch
import test_save_durability
from worlds.sc2 import slay_the_starcraft as s
import slay_hero_training as ht
import slay_stukov_hero as sh

class GraftCatalogTests(unittest.TestCase):
    def test_timed_life_is_on_complete_unit(self):
        from pathlib import Path
        from xml.etree import ElementTree as ET

        root = Path(ht.__file__).parent / "slay_stukov_experiments/Base.SC2Data/GameData"
        catalogs = [ET.parse(p) for p in root.glob("*.xml")]
        for host, samples in {
            "Civilian": ("Zergling", "Larva"),
            "Marine": ("Zealot", "Adept", "Baneling", "Hydralisk", "Queen"),
        }.items():
            timer = f"SpireGraft{host}TimedLife"
            durations = [n.get("value") for c in catalogs
                         for n in c.findall(f"CBehaviorBuff[@id='{timer}']/Duration")]
            self.assertEqual(durations, ["60"])
            for sample in samples:
                for suffix in ("", "Burrowed"):
                    uid = f"SpireExperiment_SEInfested{host}{sample}{suffix}"
                    with self.subTest(unit=uid):
                        # A timer-only definition loaded first can leave a 1 HP unit.
                        units = [u for c in catalogs for u in c.findall(f"CUnit[@id='{uid}']")]
                        self.assertEqual(len(units), 1)
                        unit = units[0]
                        self.assertGreater(float(unit.find("LifeMax").get("value")), 1)
                        self.assertTrue(unit.findall("AbilArray"))
                        self.assertTrue(unit.findall("CardLayouts"))
                        self.assertEqual(len(unit.findall(f"BehaviorArray[@Link='{timer}']")), 1)


class HeroAutocastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from xml.etree import ElementTree as ET

        root = Path(ht.__file__).parent / "slay_stukov_experiments/Base.SC2Data"
        cls.catalog = ET.parse(root / "GameData/ZZZHeroTraining.xml")
        cls.cards = ET.parse(root / "Scripts/HeroTrainingCards.xml")

    def test_auto_pages_route_history_only_orders_and_preserve_defaults(self):
        gate = self.catalog.find("CValidatorUnitCompareBehaviorCount[@id='HTScheduled']")
        self.assertEqual(gate.find("WhichUnit").get("Value"), "Caster")
        self.assertEqual([gate.find(name).get("value") for name in ("Behavior", "Compare", "Value")],
                         ["HTGate", "GT", "0"])
        off = {"AP_SH_StukovInfestedTerrans", "AP_SH_DynamicAssault"}
        for hero, prefix, first in (("AP_K5Kerrigan", "HTK", 7), ("AP_InfestedStukov", "HTS", 6)):
            slots = [f"{prefix}{i}Ready" for i in (*range(first, 13), *range(15, 23))]
            buttons = [b for page in ("HTAuto", "HTAutoNext")
                       for b in self.cards.findall(f"CUnit[@id='{hero}']/CardLayouts[@CardId='{page}']/LayoutButtons")
                       if b.get("Requirements", "").startswith(prefix)]
            self.assertCountEqual([b.get("Requirements") for b in buttons], slots)
            commands = [b.get("AbilCmd").split(",")[0] for b in buttons]
            self.assertEqual(len(set(commands)), len(slots))
            if prefix == "HTS":
                self.assertTrue(off.issubset(commands))
            for link in commands:
                with self.subTest(ability=link):
                    ability, = [a for a in self.catalog.findall(f"*[@id='{link}']") if a.tag.startswith("CAbil")]
                    flags = {f.get("index"): f.get("value") for f in ability.findall("Flags")}
                    self.assertEqual(flags["AutoCast"], "1")
                    self.assertEqual(flags["AutoCastOn"], "0" if link in off else "1")
                    checks = [v.get("value") for v in ability.findall("AutoCastValidatorArray")]
                    if prefix == "HTS" or link == "HTK22":
                        self.assertEqual(checks, ["HTScheduled"])
                    else:
                        self.assertNotIn("HTScheduled", checks)
                        slot = next(b.get("Requirements")[3:-5] for b in buttons
                                    if b.get("AbilCmd").split(",")[0] == link)
                        self.assertEqual(checks, ["HTKAutoCheck" + slot])
                        combined = self.catalog.find(f"CValidatorCombine[@id='{checks[0]}']")
                        self.assertIn("HTAutoLearned" + slot, [v.get("value") for v in combined.findall("CombineArray")])
                        self.assertGreater(float(ability.find("AutoCastRange").get("value")), 0)
                        for check in checks:
                            self.assertTrue(any(n.tag.startswith("CValidator")
                                                for n in self.catalog.findall(f"*[@id='{check}']")))

    def test_kerrigan_morphs_block_extra_casts(self):
        self.assertIsNotNone(self.cards.find("CUnit[@id='AP_K5KerriganPsiStrike']/BehaviorArray[@Link='HTKMoving']"))
        for link in ("AP_K5KerriganBurrowedDisabler", "HTKMoving"):
            disabled = self.catalog.findall(f"CBehaviorBuff[@id='{link}']/Modification/AbilLinkDisableArray")
            expected = {"KtPower", "AP_KerriganVoidCoopCrushingGripWave", "AP_KerriganVoidCoopEconDrop"}
            expected.update(f"HTK{i}" for i in range(13, 23))
            self.assertTrue(expected.issubset(v.get("value") for v in disabled), link)


class HeroShopTests(unittest.TestCase):
    def setUp(self):
        self.ctx=SimpleNamespace(mission_id_to_location_ids={}, slay_config=dict(
            commander_mode=True, game_mode="expedition", commander_id="kerrigan",stukov_experiments=True))
        self.store={}
        self.cycle=2
        self.items={s.KERRIGAN_UNLOCK:1,sh.STUKOV_HERO_UNLOCK:1}
        for obj,key,value in [
            (s,'state',lambda c:self.store),
            (s,'_logic_owned_item_counts',lambda c:{**self.items,**self.store.get("purchases",{})}),
            (s,'victory_count',lambda c:self.cycle),
            (s,'_persist_state',lambda c:True),
            (ht,'kerrigan_build',lambda s,c,h:(150,[],150-ht.spent_points(ht.ledger(s,c,h),h))),
            (ht,'transaction',lambda s,c,f:f())]:
            mock=patch.object(obj,key,value);mock.start();self.addCleanup(mock.stop)
    def frame(self,h):
        self.ctx.slay_config["commander_id"]=h
        panel=SimpleNamespace(ctx=self.ctx,rules=s,commander=h,lab_actions={})
        return ht.snapshot(panel,s._logic_owned_item_counts(self.ctx),150,150)
    def test_catalog(self):
        for h in [ht.K,ht.S]:
            frame=self.frame(h)
            self.assertEqual(len(list(ht.listing(s,self.ctx,h,150))),20 if h==ht.K else 26)
            ids=[r['id'] for r in frame['rows']]
            self.assertEqual(len(set(ids)),4)
            self.assertTrue(all(r['category'] in ('auto','manual','passive') for r in frame['rows']))
            self.assertEqual(len(ht.packet(s,self.ctx).split()[3]),39)

    def test_kerrigan_catalog_cannot_resell_talents(self):
        from slay_kerrigan_catalog import TALENTS
        tree_ids={row[4] for row in TALENTS if row[4]}
        tree_names={row[0] for row in TALENTS}
        for level in (1, 150):
            offers=list(ht.listing(s,self.ctx,ht.K,level))
            self.assertTrue(tree_ids.isdisjoint(i for i,*_ in offers))
            self.assertTrue(tree_names.isdisjoint(ht.skills()[ht.K][i-13]['name']
                                                for i,key,*_ in offers if not key))
        # An old same-floor selection must be repaired before a stale quote can spend points.
        self.frame(ht.K)
        book=ht.ledger(s,self.ctx,ht.K)
        for skill in tree_ids:
            book['offers']=[skill,13,14,15]
            self.assertFalse(ht.execute(s,self.ctx,ht.K,0,self.cycle,'buy',skill))
            rows=self.frame(ht.K)['rows']
            self.assertEqual(len(rows),4)
            self.assertTrue(tree_ids.isdisjoint(int(r['id']) for r in rows))
            self.assertEqual([r['id'] for r in rows[:3]],['13','14','15'])

    def test_rotation(self):
        for h in (ht.K,ht.S):
            self.cycle=2
            ids=[int(r['id']) for r in self.frame(h)['rows']]
            missing=next(i for i in range(13,31) if i not in ids)
            self.assertFalse(ht.execute(s,self.ctx,h,0,2,'buy',missing))
            self.assertTrue(ht.execute(s,self.ctx,h,0,2,'buy',ids[0]))
            import json
            self.store=json.loads(json.dumps(self.store))
            rows=self.frame(h)['rows']
            self.assertEqual(ids,[int(r['id']) for r in rows])
            self.assertTrue(rows[0]['owned'])
            self.assertFalse(rows[0]['token'])
            self.cycle+=1
            self.assertFalse(ht.execute(s,self.ctx,h,1,2,'buy',ids[1]))
            new=self.frame(h)['rows']
            self.assertEqual(len(new),4)
            self.assertTrue(set(ids).isdisjoint(int(r['id']) for r in new))

    def test_small_pool(self):
        pool={i for i,*_ in ht.listing(s,self.ctx,ht.K,150)}
        with patch.object(ht,'owned',return_value=pool-{13,14}):
            self.assertEqual({r['id'] for r in self.frame(ht.K)['rows']},{'13','14'})
        self.cycle+=1
        with patch.object(ht,'owned',return_value=pool):
            self.assertEqual(self.frame(ht.K)['rows'],[])

    def test_buy(self):
        for h in [ht.K,ht.S]:
            self.frame(h)
            idx=32 if h==ht.K else 7
            ht.ledger(s,self.ctx,h)["offers"]=[13,idx,15,21]
            def act(rev,*args):
                return ht.execute(s,self.ctx,h,rev,2,*args)
            self.assertFalse(act(0,"buy","relic::x"))
            self.assertTrue(act(0,"buy",13))
            self.assertFalse(act(0,"buy",13))
            self.assertFalse(act(1,"buy",13))
            self.assertFalse(act(1,"place",13))
            ht.ledger(s,self.ctx,h)['bench']=[13]
            self.assertEqual(ht.packet(s,self.ctx).split()[3][12],"1")
            self.assertTrue(act(1,"buy",idx))
            self.assertEqual(self.store["purchases"][ht.NATIVE[h][idx]],1)
            self.assertFalse(act(2,"buy",idx))
            self.assertTrue(act(2,"undo",13))
            self.assertFalse(act(3,"undo",13))
            self.assertTrue(act(3,"undo",idx))
            self.assertEqual(ht.ledger(s,self.ctx,h)["spent"],0)
            self.assertFalse(act(4,"buy","potion::combat_1"))
            self.assertFalse(act(4,"buy","potion::combat_2"))
            self.assertFalse(act(4,"undo","potion::combat_1"))

    def test_legacy_energy_reserves_are_ignored(self):
        for h in (ht.K,ht.S):
            self.frame(h)
            book=ht.ledger(s,self.ctx,h)
            book['learned']=[15]
            original=ht.packet(s,self.ctx)
            self.assertEqual(original.split()[2],'0')
            self.assertEqual(original.split()[3][14],'1')
            for old in (0,25,50):
                book['reserve']=old
                frame=self.frame(h)
                self.assertNotIn('reserve',frame)
                self.assertNotIn('reserves',frame)
                self.assertEqual(ht.packet(s,self.ctx),original)
                self.assertFalse(ht.execute(s,self.ctx,h,frame['revision'],self.cycle,'reserve',old))

    def test_every_learned_skill_is_enabled(self):
        for h in (ht.K,ht.S):
            self.frame(h)
            with patch.object(ht,'owned',return_value=set(range(1,40))):
                self.assertEqual(ht.packet(s,self.ctx).split()[3],'1'*39)
            self.assertNotIn('slots',self.frame(h))

    def test_mutations_replace_paid_skills_without_double_refund(self):
        from facility import Facility
        from slay_commanders import panel_skill_available
        self.frame(ht.K)
        old=[ht.NATIVE[ht.K][i] for i in (7,31,32)]
        self.store['purchases']=dict.fromkeys(old,1)
        book=ht.ledger(s,self.ctx,ht.K)
        book.update(offers=[7,31,13,14],native=old,spent=18,prepare=2,undo={'7':4})
        self.assertFalse(ht.execute(s,self.ctx,ht.K,0,2,'buy',31))
        panel=Facility(s,self.ctx)
        self.assertEqual(len(ht.tree_skills()),13)
        for name in ht.tree_skills():
            self.assertFalse(panel_skill_available(s,self.ctx,name))
            self.assertFalse(panel.has_room(name,{}))
        for _ in range(2):
            frame=self.frame(ht.K)
            ids=[int(row['id']) for row in frame['rows']]
            self.assertEqual(len(set(ids)),4)
            self.assertEqual(ids[:2],[13,14])
            self.assertTrue({7,31,32}.isdisjoint(ids))
            self.assertEqual(frame['spent'],7)
            self.assertFalse(ht.execute(s,self.ctx,ht.K,0,2,'undo',7))
            self.assertEqual([ht.packet(s,self.ctx).split()[3][i-1] for i in (7,31,32)],['1']*3)
        self.assertEqual(ht.spent_points(book,ht.S),18)
        self.ctx.slay_config['commander_mode']=False
        self.assertTrue(panel_skill_available(s,self.ctx,old[0]))

    def test_old_save_and_hero_isolation(self):
        self.items[ht.NATIVE[ht.K][7]]=1
        k=self.frame(ht.K)
        self.assertEqual(k['spent'],0)
        self.assertEqual(ht.packet(s,self.ctx).split()[3][6],'1')
        self.assertFalse(ht.execute(s,self.ctx,ht.K,0,2,'buy',7))
        self.assertFalse(ht.execute(s,self.ctx,ht.S,0,2,'buy',13))
        self.frame(ht.S)
        self.assertEqual(ht.packet(s,self.ctx).split()[3][6],'0')
        self.ctx.slay_config['commander_id']='raynor'
        self.assertIsNone(ht.packet(s,self.ctx))
        self.ctx.slay_config['stukov_experiments']=False
        self.assertIsNone(self.frame(ht.S))
        del self.items[s.KERRIGAN_UNLOCK]
        self.assertIsNotNone(self.frame(ht.K))
        self.assertEqual(ht.packet(s,self.ctx).split()[3][6],'1')
        self.store.setdefault('rooms',{})['disabled_items']=[s.KERRIGAN_UNLOCK]
        self.assertIsNone(self.frame(ht.K))
        self.assertIsNone(ht.packet(s,self.ctx))

    def test_quote_and_balance(self):
        import facility
        h=ht.K
        panel=facility.Facility(s,self.ctx)
        self.frame(h)
        ht.ledger(s,self.ctx,h)["offers"]=[13,7,15,21]
        with patch.object(ht,'kerrigan_build',return_value=(1,[],1)):
            self.assertFalse(ht.execute(s,self.ctx,h,0,2,'buy',13))
        frame=ht.snapshot(panel,self.items,150,150)
        token=next(r['token'] for r in frame['rows'] if r['id']=='13')
        self.assertTrue(panel.buy(token))
        self.assertFalse(panel.buy(token))
        self.assertFalse(panel.buy(next(r['token'] for r in frame['rows'] if r['id']=='15')))
        self.assertFalse(ht.execute(s,self.ctx,h,1,1,'undo',13))
        self.assertEqual(ht.ledger(s,self.ctx,h)['spent'],7)

    def test_generated_command_cards(self):
        import xml.etree.ElementTree as ET
        path=ht.Path(ht.__file__).parent/'slay_stukov_experiments/Base.SC2Data'
        root=ET.parse(path/'GameData/ZZZHeroTraining.xml')
        cards=ET.parse(path/'Scripts/HeroTrainingCards.xml')
        gates={e.get('id') for e in root.findall('CRequirement')}
        buttons={e.get('id') for e in root.findall('CButton')}
        for h,unit in [('K','AP_K5Kerrigan'),('S','AP_InfestedStukov')]:
            forms=cards.findall(f"CUnit[@id='{unit}']")
            added=[a.get("Link") for u in forms for a in u.findall("AbilArray")]
            self.assertCountEqual(added,[f"HT{h}{i}" for i in range(13,23)]+(["KtPower"] if h=="K" else []))
            for unit_row in forms:
                for btn in unit_row.findall('CardLayouts/LayoutButtons'):
                    if btn.get('Face','').startswith('HT'):
                        self.assertIn(btn.get('Face'),buttons)
                        if btn.get('Requirements'):self.assertIn(btn.get('Requirements'),gates)
            for i in range(13,31):
                self.assertIn(f'HT{h}{i}',buttons)
            positions=set()
            seen=set()
            for form in forms:
                for card in form.findall('CardLayouts'):
                    for btn in card.findall('LayoutButtons'):
                        face=btn.get('Face','')
                        if not face.startswith('HT') or face.startswith('HTSPrimal'):continue
                        cell=(card.get('index'),btn.get('Row'),btn.get('Column'))
                        self.assertNotIn(cell,positions)
                        positions.add(cell)
                        seen.add(btn.get('AbilCmd',face).split(',')[0])
            for i in range(13,31):
                self.assertIn(f'HT{h}{i}',seen)

    def test_native_guides(self):
        import xml.etree.ElementTree as ET
        path=ht.Path(ht.__file__).parent/'slay_stukov_experiments/Base.SC2Data'
        root=ET.parse(path/'GameData/ZZZHeroTraining.xml')
        radii={'HTK13':3,'HTK19':2.5,'HTK21':2.5,'HTK22':2.5,
               'HTS13':3,'HTS16':5,'HTS18':1.5,'HTS20':2.5,'HTS21':3,'HTS22':4}
        targets={e.get('id') for e in root.findall('CAbilEffectTarget') if e.get('id').startswith('HT')}
        self.assertEqual(len(targets),17)
        for key in targets:
            self.assertIsNotNone(root.find(f"CActorRange[@abil='{key}'][@parent='RangeAbil']"))
            if key in radii:
                self.assertIsNotNone(root.find(f"CActorSplat[@abil='{key}'][@parent='ZergCursorSplat']"))
                effect=root.find(f"CAbilEffectTarget[@id='{key}']/CursorEffect").get('value')
                self.assertEqual(float(root.find(f"CEffectEnumArea[@id='{effect}']/AreaArray").get('Radius')),radii[key])
        quad=root.find("CActorQuad[@abil='HTS14']")
        self.assertEqual([quad.find(k).get('value') for k in ('Width','Height')],['2','8'])
        self.assertEqual(quad.find('On').get('Send'),'Create GuideRegionQuadPerpendicular')


class KerriganCardTests(unittest.TestCase):
    """Resolve the three unit layouts with mutually exclusive gates, including relic slots."""
    @classmethod
    def setUpClass(cls):
        from xml.etree import ElementTree as ET
        cls.ap = ht.Path(ht.__file__).parent
        cls.exp = cls.ap / 'slay_stukov_experiments'
        cls.data = ET.parse(cls.exp / 'Base.SC2Data/GameData/ZZZHeroTraining.xml')
        cls.cards = ET.parse(cls.exp / 'Base.SC2Data/Scripts/HeroTrainingCards.xml')
        cls.forms = ET.parse(cls.ap / 'SpireKerriganTalents.xml')
        cls.units = ('AP_K5Kerrigan', 'AP_K5KerriganBurrowed', 'AP_K5KerriganPsiStrike')
        cls.gates = {e.get('id'): e.find("NodeArray[@index='Show']").get('Link')
                     for doc in (cls.data, cls.forms) for e in doc.findall('CRequirement')
                     if e.find("NodeArray[@index='Show']") is not None}
        cls.ops = {}
        for doc in (cls.data, cls.forms):
            for node in doc.getroot():
                if node.tag in ('CRequirementAnd','CRequirementOr','CRequirementNot'):
                    operation, args = cls.ops.setdefault(node.get('id'), (node.tag, {}))
                    args.update({e.get('index'): e.get('value') for e in node.findall('OperandArray')})

    def shown(self, button, flags):
        def check(key):
            if key not in self.ops:
                return key in flags
            op, args = self.ops[key]
            if op == 'CRequirementNot':
                return not check(args['0'])
            return (any if op == 'CRequirementOr' else all)(check(arg) for arg in args.values())
        req = button.get('Requirements')
        if req == 'APRogueHaveBlink':
            return 'APRogueCountBlinkUnlocked' in flags
        if req == 'APRogueRelicIceRequirement':
            return 'APRogueRelicIceCount' in flags
        return not req or check(self.gates[req])

    def test_form_only_and_early_game_tabs(self):
        additions = {'KtPower', 'AP_KerriganVoidCoopEconDrop', 'AP_KerriganVoidCoopCrushingGripWave'}
        for unit, disabler in zip(self.units, (None, 'AP_K5KerriganBurrowedDisabler', 'HTKMoving')):
            path = f"CUnit[@id='{unit}']"
            if disabler:
                extra = {node.get('Link') for node in self.cards.findall(path+'/AbilArray')}
                self.assertTrue(additions <= extra)
                disabled = self.data.findall(f"CBehaviorBuff[@id='{disabler}']/Modification/AbilLinkDisableArray")
                self.assertTrue(additions <= {node.get('value') for node in disabled})
            main = self.cards.find(path+"/CardLayouts[@index='0']")
            more = self.cards.find(path+"/CardLayouts[@CardId='HTManualNext']")
            for rank in range(5):
                flags = {'HTKMode', f'KtForm{rank}'}
                tabs = [b.get('SubmenuCardId') for b in main if b.get('Type')=='Submenu' and self.shown(b, flags)]
                self.assertEqual(tabs, ['HTManualNext'] if rank else [])
                forms = [b.get('Face') for b in more if b.get('AbilCmd')=='KtPower,Execute' and self.shown(b, flags)]
                self.assertEqual(forms, [f'KtForm{rank}'] if rank else [])
            for flag, tab in [('HTK21Ready','HTAuto'), ('HTKBase36','HTPass'), ('APRogueRelicIceCount','HTAuto')]:
                self.assertTrue(self.shown(main.find(f"LayoutButtons[@SubmenuCardId='{tab}']"), {'HTKMode',flag}))

    def test_lotv_kerrigan_uses_one_player_catalog(self):
        # LotV imports Player both directly and through TradeSystem. Triggers
        # also imports it via Patches. Redirecting just the first path loads
        # the same K5 AbilArray twice and invalidates an in-game comparison.
        import re
        import slay_mapcache as cache
        root = self.ap.parents[3]
        maps = root / 'Maps/ArchipelagoCampaign/LotV'
        if not maps.is_dir() or not (root / 'Mods/ArchipelagoTriggers.SC2Mod').is_dir():
            self.skipTest('Editable campaign dependencies not installed')
        pattern = rb'Mods\\(?:[A-Za-z0-9_]+\\)*Archipelago[A-Za-z0-9_]+\.SC2Mod'
        def links(doc, member):
            data = cache._runtime_dependencies((doc/member).read_bytes()).replace(b'/',b'\\')
            return {name.decode() for name in re.findall(pattern,data)}
        for mission in ('ap_sky_shield','ap_temple_of_unification','ap_the_host'):
            seen = set()
            pending = [maps / (mission + '.SC2Map')]
            while pending:
                doc = pending.pop()
                refs = links(doc,'DocumentInfo')
                self.assertEqual(refs,links(doc,'DocumentHeader'),doc.name)
                for ref in refs - seen:
                    seen.add(ref)
                    pending.append(root / 'Mods' / ref.split('\\')[-1])
            self.assertEqual({p for p in seen if p.endswith('\\ArchipelagoPlayer.SC2Mod')},
                             {r'Mods\SlayZhCNRuntime\ArchipelagoPlayer.SC2Mod'})

    def test_epilogue_morph_is_not_loaded_into_the_k5_ability_chain(self):
        from xml.etree import ElementTree as ET
        import slay_mapcache as cache
        obsolete = 'GameData/PlayerSummons/AmonKerriganOverride.xml'
        index = self.ap.parents[3] / 'Mods/ArchipelagoTriggers.SC2Mod/Base.SC2Data/GameData.xml'
        fixture = (f'<Includes><Catalog path="{obsolete}" />'
                   '<Catalog path="GameData/PlayerSummons/UnitData.xml"/></Includes>').encode()
        def paths(data):
            return [e.get('path').replace('\\', '/') for e in ET.fromstring(data).findall('Catalog')]
        windows = fixture.replace(obsolete.encode(), obsolete.replace('/', '\\').encode())
        for raw in (fixture, windows, index.read_bytes() if index.exists() else fixture):
            fixed = cache._isolate_kerrigan_morphs(raw)
            self.assertEqual(paths(fixed), [p for p in paths(raw) if p != obsolete])
            self.assertNotIn(obsolete, paths(fixed))
            self.assertEqual(cache._isolate_kerrigan_morphs(fixed), fixed)
        self.assertNotIn('AP_PS_AmonNormalKerrigan', (self.ap / 'APRogue.galaxy').read_text('utf8'))

    def test_merged_native_layouts(self):
        from xml.etree import ElementTree as ET
        from itertools import product
        import slay_mapcache as cache
        mods = self.ap.parents[3] / 'Mods'
        player = mods / 'ArchipelagoPlayer.SC2Mod'
        triggers = mods / 'ArchipelagoTriggers.SC2Mod'
        if not (player / cache._PLAYER_UNITS).is_file() or not (triggers / cache._ROYAL_RELICS).is_file():
            self.skipTest('Editable SC2 player and trigger mods not installed')
        source = (player / cache._PLAYER_UNITS).read_bytes()
        merged = ET.fromstring(cache._training_kerrigan(source))
        blink = ET.fromstring(cache._stukov_nest_catalog((triggers / cache._ROGUE_CATALOG).read_bytes(), cache._ROGUE_CATALOG))
        stim = ET.fromstring(cache._stukov_lab_units((triggers / cache._ROYAL_RELICS).read_bytes(), cache._ROYAL_RELICS))
        shared = set()
        for name in self.units:
            layers = [doc.find(f"CUnit[@id='{name}']") for doc in (merged, blink, stim)]
            abilities = [a.get('Link') for u in layers for a in u.findall('AbilArray')]
            shared.update(abilities)
            self.assertEqual(len(abilities), 31 if name.endswith('PsiStrike') else 30)
            self.assertEqual(len(abilities), len(set(abilities)))
            self.assertEqual([a.get('index') for a in layers[0].findall('AbilArray')],
                             [str(i) for i in range(len(abilities))])
            self.assertTrue({'APRogueBlink', 'APRogueRelicIceStim', 'KtPower', 'move', 'stop',
                             *(f'HTK{i}' for i in range(13, 23))} <= set(abilities))
            pages = {}
            for unit in layers:
                for i, card in enumerate(unit.findall('CardLayouts')):
                    pages.setdefault(int(card.get('index',i)), []).extend(card)
            for mode, has_blink, has_stim in product((False,True), repeat=3):
                flags = set()
                if mode:
                    flags.update(('HTKMode','KtForm4'))
                    flags.update(f'HTK{i}Ready' for i in range(1,31))
                    flags.update(f'HTKBase{i}' for i in range(31,38))
                if has_blink: flags.add('APRogueCountBlinkUnlocked')
                if has_stim: flags.add('APRogueRelicIceCount')
                for index in ((0,2,3,4,5,6) if mode else (0,1)):
                    positions = set()
                    for button in pages[index]:
                        if not self.shown(button,flags):continue
                        cmd = button.get('AbilCmd','').split(',')[0]
                        if cmd == 'attack' and cmd not in abilities:continue
                        if cmd:self.assertIn(cmd,abilities)
                        pos = tuple(button.get(k) if k in button.attrib else button.find(k).get('value') for k in ('Row','Column'))
                        self.assertNotIn(pos,positions,(name,index,flags,button.attrib))
                        positions.add(pos)
                if not mode and has_blink and has_stim:
                    # Both relics must remain usable even before an ultimate is learned.
                    self.assertTrue(any(b.get('SubmenuCardId')=='ULT1' and self.shown(b,flags) for b in pages[0]))
                    self.assertTrue(any(b.get('Face')=='APRogueRelicIceStim' and self.shown(b,flags) for b in pages[1]))
        # A 31st ability on the base form can be the 33rd across the shared
        # morph chain, even when none of the three forms exceeds 31 alone.
        self.assertEqual(len(shared), 32)
        self.assertTrue({'AP_K5KerriganMorph', 'AP_K5KerriganUnburrow'} <= shared)
        marker = b'<CUnit id="AP_K5Kerrigan">'
        overflow = source.replace(marker, marker+b'<AbilArray Link="Overflow"/>', 1)
        with self.assertRaisesRegex(ValueError, 'Invalid Kerrigan ability layout'):
            cache._training_kerrigan(overflow)

    def test_training_shortcuts_are_unique_per_page(self):
        import slay_kerrigan_combat as combat
        for locale in ('zhCN','enUS'):
            path = self.exp / (locale+'.SC2Data') / 'LocalizedData/GameHotkeys.txt'
            keys = {line.split('=',1)[0].split('/')[-1]:line.split('=',1)[1] for line in path.read_text('utf-8-sig').splitlines() if '=' in line}
            keys.update({key.split('/')[-1]:value for key,value in combat.hotkeys().items()})
            self.assertEqual(keys['HTKFace3N14'],'T')
            for name in self.units:
                for page in self.cards.findall(f"CUnit[@id='{name}']/CardLayouts"):
                    used = {'A','S','M','H','P','R',keys['SpireRelicBlink']} if page.get('index')=='0' else set()
                    form_keys = set()
                    for b in page:
                        face = b.get('Face','')
                        if face.startswith('KtForm'):
                            form_keys.add(keys[face])
                            continue
                        if face not in keys or face.startswith('Burrow'):continue
                        self.assertNotIn(keys[face],used,(name,face))
                        used.add(keys[face])
                    self.assertTrue(form_keys.isdisjoint(used))
