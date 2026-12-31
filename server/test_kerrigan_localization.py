"""SC2 combat strings, including dynamic keys that the XML validator cannot see."""
from collections import Counter
from pathlib import Path
import re
import sys
import unittest
from xml.etree import ElementTree

AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
sys.path.insert(0, str(AP))
import slay_kerrigan_combat as combat
import slay_kerrigan_swarm as swarm
import slay_mapcache as cache
import slay_tactical_supplies as supplies


class CombatStrings(unittest.TestCase):
    def test_council_flat_bonuses_match_the_launcher_and_all_passive_cards(self):
        from slay_kerrigan import SPECIALTY_IDS
        from slay_kerrigan_army import SPECIALTIES

        xml = ElementTree.fromstring(swarm.catalog())
        zh, en = swarm.strings(), swarm.strings('enUS')
        # The second display group ends in KaEye. From then on the KaS
        # numbers differ from the launcher row by one.
        life = (10,10,32,13,16,45,40,26,60,65,80,26,30,40,145,55,0,165,200,70,0,50,40,40,55,0,45,0)
        attack = {1:1, 2:1, 4:10, 5:2, 6:7, 9:7, 11:7, 12:3, 28:1}
        for i,(sid,row,hp) in enumerate(zip(SPECIALTY_IDS,SPECIALTIES,life,strict=True),1):
            with self.subTest(queen=row[0],unit=row[1]):
                key = 'KaEye' if sid == 28 else f'KaS{sid}'
                mod = xml.find(f"CBehaviorBuff[@id='{key}']/Modification")
                self.assertIsNotNone(mod)
                self.assertEqual([int(v.get('value')) for v in mod.findall("VitalMaxArray[@index='Life']")],
                                 [hp] if hp else [])
                damage = {v.get('index'): int(v.get('value')) for v in mod.findall("DamageDealtUnscaled")}
                self.assertEqual(damage, dict.fromkeys(('Melee','Ranged'),attack[i]) if i in attack else {})
                for level in (1,2,3):
                    token = f'Button/Tooltip/KaSpec{i}L{level}'
                    self.assertIn(row[3],zh[token])
                    if hp:
                        self.assertIn(f'生命 +{hp}',row[3])
                        self.assertIn(f'+{hp} life',en[token])
                    if i in attack:
                        label,word = ('引爆伤害','detonation') if i == 4 else ('普攻','basic attack')
                        self.assertIn(f'{label} +{attack[i]}。',row[3])
                        self.assertIn(f'+{attack[i]} {word} damage.',en[token])
        spines = xml.findall("CBehaviorBuff[@id='KaSpines']/Modification/DamageDealtUnscaled")
        self.assertEqual({v.get('index'): v.get('value') for v in spines},{'Melee':'3','Ranged':'3'})
        self.assertIn('提高3点',zh['Behavior/Tooltip/KaSpines'])
        self.assertIn('3 weapon damage',en['Behavior/Tooltip/KaSpines'])
        for i in (11,25):
            self.assertIn('普攻 +3。',SPECIALTIES[i-1][3])
            self.assertRegex(en[f'Button/Tooltip/KaSpec{i}L1'],r'\+3 (?:basic|Locust) attack damage\.')

    def test_council_cooldowns_and_marks_fit_the_native_duration(self):
        xml = ElementTree.fromstring(swarm.catalog())
        script = (AP / 'SpireKerriganSwarm.galaxy').read_text('utf8')
        limits = {b.get('id'): float(b.find('Duration').get('value'))
                  for b in xml.findall('CBehaviorBuff') if b.find('Duration') is not None}
        # SC2 silently truncates UnitBehaviorSetDurationRemaining to Duration.
        for key, span in re.findall(r'KaTime\(\w+,"(Ka\w+)",([0-9.]+)\)',script):
            self.assertGreaterEqual(limits[key],float(span),key)
        for index, span in re.findall(r'KaOnce\(\w+,(\d+),([0-9.]+)\)',script):
            self.assertGreaterEqual(limits['KaWait'+index],float(span),index)
        for index in (58,66):
            self.assertGreaterEqual(limits[f'KaWait{index}'],12)
        self.assertIn('KaCC(v,"KaRoot",0.75,12.0)',script)
        self.assertIn('KaCC(v,"KaStun",0.5,12.0)',script)
        self.assertIn('KaCC(v,"KaMute",1.5,12.0)',script)
        self.assertIn('KaOnce(v,66,12.0)',script)
        self.assertIn('KaTime(v,"KaSlow20",3.0)',script)
        self.assertIn('16,1,"KaStun",0.375)',script)
        self.assertIn('16,1,"KaStun",0.75)',script)

    def test_brood_kills_advance_both_launch_clocks_independently(self):
        script = (AP / 'SpireKerriganSwarm.galaxy').read_text('utf8')
        body = script.split('void KaAdvanceBrood(unit host){',1)[1].split('\n}',1)[0]
        self.assertIn('UnitBehaviorCount(host,"KaBroodKills")>=2',body)
        self.assertIn('UnitGetCooldown(host,link)',body)
        self.assertIn('UnitWeaponPeriodRemaining(host,i)',body)
        # A normal 15 second launch reports a 240-loop weapon period. The two
        # clocks intentionally use different units even on the same unit.
        self.assertIn('fixed seconds=3.0;',body)
        self.assertIn('UnitModifyCooldown(host,link,MaxF(0.0,remaining-seconds),c_cooldownOperationSet)',body)
        self.assertIn('UnitWeaponSetPeriodRemaining(host,i,MaxF(0.0,remaining-seconds*16.0))',body)
        self.assertIn('weapon=="AP_LocustLaunch"||weapon=="AP_LocustFlyingLaunch"',body)
        self.assertIn('KaAdvanceBrood(v);',script)
        self.assertIn('16只',swarm.strings()['Button/Tooltip/KaCast17'])

    def test_spawned_queen_and_legacy_blank_player_tips(self):
        keys = ('Weapon/Tip/AP_AcidSpines', 'Weapon/Tip/AP_Talons',
                'Behavior/Tooltip/AP_ScoutNerazimPilotBuff',
                'Button/Tooltip/AP_HaveNovaGadgetDefensiveDroneSummon',
                'Button/Tooltip/AP_KerriganUltimateAbilites')
        for end in ('\r\n', '\n'):
            src = end.join(k+'=又' for k in keys).encode('utf-8-sig')
            expected = end.join(k+'=' for k in keys).encode('utf-8-sig')
            self.assertEqual(cache._player_tooltips(src), expected)
            self.assertEqual(cache._player_tooltips(expected), expected)
        authored = 'Weapon/Tip/AP_AcidSpines=又一次攻击\nButton/Name/Other=又'.encode()
        self.assertEqual(cache._player_tooltips(authored), authored)

    def table(self, data):
        pairs = [line.split("=", 1) for line in data.decode("utf-8-sig").splitlines() if line]
        self.assertEqual(len(pairs), len(dict(pairs)), "duplicate SC2 text key")
        return dict(pairs)

    def bilingual(self, zh, en):
        self.assertEqual(zh.keys(), en.keys())
        for key, value in zh.items():
            with self.subTest(key=key):
                self.assertRegex(value, r"[\u4e00-\u9fff]")
                self.assertTrue(en[key].strip())
                self.assertNotRegex(en[key], r"[\u4e00-\u9fff]")
                # Word order differs across languages. Keep gameplay values and rich text in sync.
                tokens = r"<[^>]+>|\d+(?:\.\d+)?%?"
                self.assertEqual(Counter(re.findall(tokens, value)), Counter(re.findall(tokens, en[key])))

    def test_kerrigan_overlays(self):
        zh, en = (self.table(cache._kh_strings(locale)) for locale in ("zhCN", "enUS"))
        self.bilingual(zh, en)
        self.assertEqual(zh, swarm.strings() | combat.strings())
        script = (AP / "SpireKerriganSwarm.galaxy").read_text("utf8")
        keys = set(re.findall(r'StringExternal\("(Slay/Kh/\w+)"\)', script))
        keys.update("Slay/Kh/" + token for token in re.findall(r'KhNotice\("(\w+)"\)', script))
        for idx in range(1, 7):
            key = f"Slay/Kh/Will{idx}"
            keys.add(key)
            for lang in (zh, en):
                self.assertIn(lang[f"Behavior/Name/KhWill{idx}"], lang[key])
        for xml in (combat.catalog(), swarm.catalog()):
            keys.update(re.findall(r'"((?:Behavior|Button|Unit)/(?:Name|Tooltip|Description)/K[ht]\w+)"', xml))
        self.assertFalse(keys - zh.keys())
        self.assertIn("粉碎勒握", zh["Behavior/Tooltip/KtEcho"])
        self.assertIn("虫道网络", zh["Slay/Kh/Nydus"])

    def test_journey_relics_and_recruitment(self):
        from slay_kerrigan_catalog import relic_entries, QUEENS, QUEEN_TECH
        from slay_kerrigan import queen_offer
        relics=list(relic_entries().values())
        self.assertEqual(len(relics),11)
        for r in relics:
            for field in ('name','description'):
                self.assertRegex(r[field]['zhCN'], r'[\u4e00-\u9fff]')
                self.assertNotRegex(r[field]['enUS'], r'[\u4e00-\u9fff]')
        for key,i in QUEEN_TECH.items():
            row=queen_offer(key)
            self.assertIn(QUEENS[i-1][0],row['name'])
            self.assertIn(QUEENS[i-1][1],row['description'])
            self.assertNotRegex(row['description'],r'kh_queen|AP_|/Tooltip/|/Name/')

    def test_palace_map_and_hud(self):
        zh, en = (self.table((cache._PALACE / f"{locale}.txt").read_bytes()) for locale in ("zhCN", "enUS"))
        self.bilingual(zh, en)
        script = cache._COURT_SCRIPT.read_text("utf8")
        self.assertNotRegex(script, r'"[^"\n]*[\u4e00-\u9fff]')
        keys = set(re.findall(r'StringExternal\("([^"]+)"\)', script))
        for xml in (cache._PALACE / "Base.SC2Data/GameData").glob("*.xml"):
            keys.update(re.findall(r'"((?:Behavior|Unit)/(?:Name|RankName|Description|Tooltip)/Spire\w+)"',
                                   xml.read_text("utf8")))
        self.assertFalse(keys - zh.keys())

    def test_contract_panel(self):
        script = (AP / "APRogueRelicExpansion.galaxy").read_text("utf8")
        start = script.index("void APRG_LayoutContracts(")
        end = script.index("void APRG_BountyOnDeath(", start)
        keys = set(re.findall(r'StringExternal\("(Slay/Tactical/\w+)"\)', script[start:end]))
        keys.update(f"Slay/Tactical/Contract{kind}" for kind in range(10, 17))
        labels = []
        for locale in ("zhCN", "enUS"):
            values = self.table(supplies.game_strings(locale))
            labels.append({key: values[key] for key in keys})
        self.bilingual(*labels)


if __name__ == "__main__":
    unittest.main()
