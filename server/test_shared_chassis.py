"""Regression checks for the actual XML folded into SC2's trigger mod."""
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

AP = Path(__file__).resolve().parents[1] / 'runtime' / 'Runtime' / 'Archipelago'
sys.path.insert(0, str(AP))
import slay_mapcache as cache


class SharedChassis(unittest.TestCase):
    def test_royal_commands_have_one_owner(self):
        # A second record for the same unit in the same mod can silently lose its card.
        from tempfile import TemporaryDirectory
        tank = 'AP_SiegeTankMengskSieged'
        with TemporaryDirectory() as tmp:
            src = Path(tmp)
            relics = src / cache._ROYAL_RELICS
            relics.parent.mkdir(parents=True)
            relics.write_text(f'<Catalog><CUnit id="{tank}"><AbilArray Link="move"/>'
                              '<AbilArray Link="APRogueRelicIceStim"/></CUnit></Catalog>')
            rogue = (f'<Catalog><CUnit id="{tank}"><AbilArray Link="APRogueBlink"/>'
                     '<CardLayouts index="0"/></CUnit></Catalog>').encode()
            owner = ET.fromstring(cache._royal_command_cards(rogue, cache._ROGUE_CATALOG, src))
            secondary = ET.fromstring(cache._royal_command_cards(relics.read_bytes(), cache._ROYAL_RELICS, src))
            self.assertIsNone(secondary.find('CUnit'))
            self.assertEqual({a.get('Link') for a in owner.findall('CUnit/AbilArray')},
                             {'move', 'APRogueBlink', 'APRogueRelicIceStim'})
            primary = owner.find("CUnit/CardLayouts[@index='0']")
            for face in ('Blink', 'APRogueRelicIceStim', 'AP_RGX_Armaments'):
                self.assertIsNotNone(primary.find(f"LayoutButtons[@Face='{face}']"))

    def test_graft_and_base_cards(self):
        data = cache._STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData'
        for file in ('RosterData.xml', 'GraftMatrixUnitData.xml'):
            member = cache._EXPERIMENTS_CATALOG + file
            root = ET.fromstring(cache._shared_chassis_catalog((data / file).read_bytes(), member))
            for unit in root.findall("CUnit[CardLayouts]"):
                name = unit.get('id')
                if name.startswith('SpireExperiment_SEInfestedCyclone'):
                    self.assertIsNotNone(unit.find("AbilArray[@Link='AP_LockOn']"), name)
                    self.assertEqual(unit.find('WeaponArray').get('Turret'), 'AP_Cyclone', name)
                if name.startswith('SpireExperiment_SEInfestedFighterViking'):
                    card = unit.find('CardLayouts')
                    self.assertIsNotNone(card.find("LayoutButtons[@Face='AP_RipwaveMissiles']"), name)
                    self.assertIsNone(card.find("LayoutButtons[@Face='RipwaveMissiles']"), name)

    def test_research_and_grants_are_merged_once(self):
        source = (cache._STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData/ZSharedChassis.xml').read_bytes()
        shared = ET.fromstring(cache._shared_chassis_catalog(source, cache._SHARED_CHASSIS))
        self.assertIsNone(shared.find('CUnit'))
        self.assertIsNone(shared.find("CUpgrade[@id='AP_ResourceEfficiencyGhost']"))
        original = b'<Catalog><CUpgrade id="AP_ResourceEfficiencyGhost"/></Catalog>'
        patched = ET.fromstring(cache._shared_chassis_catalog(original, 'Base.SC2Data/GameData/SlayBugfixes.xml'))
        self.assertEqual(len(patched.findall('CUpgrade/EffectArray')), 10)

    def test_camp_and_infected_research_families(self):
        from slay_stukov_heart_products import specs
        from slay_stukov_culture import CULTURES, NEW_INFECTED_HOSTS, WILD_HOSTS
        rows = specs()
        for unit in NEW_INFECTED_HOSTS.values():
            self.assertEqual(rows[unit]["original_unit"], CULTURES[unit])
        for host, unit in {**WILD_HOSTS, **NEW_INFECTED_HOSTS}.items():
            family = 'biomechanical' if host in ('hellbat', 'cyclone', 'viking') else 'biological'
            for stat in ('weapons', 'armor'):
                links = rows[f'stukov_heart::upgrade::{family}_{stat}']['related_units']
                self.assertEqual(links.count(unit), 1, (host, stat))
