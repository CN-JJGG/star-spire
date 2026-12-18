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
            (ht,'kerrigan_build',lambda s,c,h:(150,[],150-ht.ledger(s,c,h).get('spent',0))),
            (ht,'transaction',lambda s,c,f:f())]:
            mock=patch.object(obj,key,value);mock.start();self.addCleanup(mock.stop)
    def frame(self,h):
        self.ctx.slay_config["commander_id"]=h
        panel=SimpleNamespace(ctx=self.ctx,rules=s,commander=h,lab_actions={})
        return ht.snapshot(panel,s._logic_owned_item_counts(self.ctx),150,150)
    def test_catalog(self):
        for h in [ht.K,ht.S]:
            frame=self.frame(h)
            self.assertEqual(len(list(ht.listing(s,self.ctx,h,150))),26)
            ids=[r['id'] for r in frame['rows']]
            self.assertEqual(len(set(ids)),4)
            self.assertTrue(all(r['category'] in ('auto','manual','passive') for r in frame['rows']))
            self.assertEqual(len(ht.packet(s,self.ctx).split()[3]),39)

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
            ht.ledger(s,self.ctx,h)["offers"]=[13,7,15,21]
            def act(rev,*args):
                return ht.execute(s,self.ctx,h,rev,2,*args)
            self.assertFalse(act(0,"buy","relic::x"))
            self.assertTrue(act(0,"buy",13))
            self.assertFalse(act(0,"buy",13))
            self.assertFalse(act(1,"buy",13))
            self.assertFalse(act(1,"place",13))
            ht.ledger(s,self.ctx,h)['bench']=[13]
            self.assertEqual(ht.packet(s,self.ctx).split()[3][12],"1")
            self.assertTrue(act(1,"buy",7))
            self.assertEqual(self.store["purchases"][ht.NATIVE[h][7]],1)
            self.assertFalse(act(2,"buy",7))
            self.assertTrue(act(2,"reserve",50))
            self.assertIn(" 50 ",ht.packet(s,self.ctx))
            self.assertTrue(act(3,"undo",13))
            self.assertFalse(act(4,"undo",13))
            self.assertTrue(act(4,"undo",7))
            self.assertEqual(ht.ledger(s,self.ctx,h)["spent"],0)
            self.assertFalse(act(5,"buy","potion::combat_1"))
            self.assertFalse(act(6,"buy","potion::combat_2"))
            self.assertFalse(act(6,"undo","potion::combat_1"))

    def test_every_learned_skill_is_enabled(self):
        for h in (ht.K,ht.S):
            self.frame(h)
            with patch.object(ht,'owned',return_value=set(range(1,40))):
                self.assertEqual(ht.packet(s,self.ctx).split()[3],'1'*39)
            self.assertNotIn('slots',self.frame(h))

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
        self.assertIsNone(self.frame(ht.K))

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
        self.assertFalse(panel.buy(frame['reserves'][0]))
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
            self.assertEqual(sum(len(u.findall('AbilArray')) for u in forms),10)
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
