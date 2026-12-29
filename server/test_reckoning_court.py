"""Boss pair, physical map isolation and native packet coverage."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from xml.etree import ElementTree as ET

import test_save_durability
from worlds.sc2 import slay_the_starcraft as s
import slay_boss_factors as b
import slay_mapcache as cache


class ReckoningCourt(unittest.TestCase):
    def test_roll_and_reload(self):
        for mid in (49, 180, 181):
            for existing in ([], [b.LAST_BASTION], ["siege_mode", b.TARRASQUE, "x"], [b.MAD, b.COURT]):
                row = dict(mission_id=mid, boss=True, mutators=existing)
                for nonce in range(12):
                    data = b.apply_node(row, {}, nonce=nonce, reroll=True)
                    pair = [m for m in data["mutators"] if m in b.FACTORS]
                    self.assertEqual(len(pair), 2)
                    self.assertIn(pair[0], b.UNIT_FACTORS)
                    self.assertEqual(pair[1], b.COURT)
                    self.assertEqual(sum(b.SEVERITY[x] for x in pair), 15)
                    self.assertEqual(b.apply_node(data, {}), data)

    def test_physical_map_and_nonboss(self):
        for mid, physical, boss in ((49, 29, True), (29, 29, True), (49, 49, False)):
            row = dict(mission_id=mid, launch_mission_id=physical, boss=boss, mutators=[b.MAD,b.COURT])
            self.assertNotIn(b.COURT, b.apply_node(row, {})["mutators"])
        self.assertIn(b.COURT,b.apply_node(dict(mission_id=29, launch_mission_id=181, boss=True),{})["mutators"])

    def test_finale_environments(self):
        for mids, environment, token in (
            ((29,140,141), b.TRINITY, '2'),
            ((71,72,73,74,224,225,226,227,228,229,230,231), b.HOST, '3'),
        ):
            for mid in mids:
                row = dict(mission_id=49, launch_mission_id=mid, boss=True, mutators=[b.LAST_BASTION,b.COURT])
                for nonce in range(8):
                    pair = b.apply_node(row, {}, nonce=nonce, reroll=True)
                    self.assertEqual(pair["mutators"][1:], [environment])
                    self.assertIn(pair["mutators"][0], b.UNIT_FACTORS)
                    self.assertEqual(pair["mutation_value"], 15)
                    self.assertEqual(b.apply_node(pair, {}), pair)
                if environment == b.HOST:
                    self.assertFalse(b.last_bastion_allowed(row))
                self.assertNotIn(environment,b.apply_node(dict(pair,boss=False),{})["mutators"])
                row["mutators"]=[b.MAD,environment]
                with patch.object(s, "node", return_value=row), patch.object(s,"enabled",return_value=True), patch.object(s,"state_ready",return_value=False), patch.object(s,"_test_override_for_mission",return_value={"effects":[],"clear":False}):
                    self.assertEqual(b.native_command(s,NS(slay_config={}),mid), "?SlayBossFactors 1 1 "+token)

    def test_tarrasque_stats(self):
        path = next(p for p, unit in cache._GROUND_BOSSES.items() if unit == "AP_BM_Tarrasque")
        src = b'<Catalog><CUnit id="AP_BM_Tarrasque"><Mover value="Fly"/><LifeMax value="20000"/><LifeArmor value="26"/><Speed value="1.6015"/></CUnit></Catalog>'
        boss = ET.fromstring(cache._ground_boss(path, src)).find("CUnit")
        self.assertEqual([boss.find(k).get("value") for k in ("LifeMax","LifeArmor","Speed")],
                         ["10000","13","0.80075"])
        src = b'<Catalog><CWeaponLegacy id="AP_BM_Tarrasque_TarrasqueAutocratBlades"><Period value="1.2053"/></CWeaponLegacy><CWeaponLegacy id="baby"><Period value="1"/></CWeaponLegacy></Catalog>'
        root = ET.fromstring(cache._ground_boss(path.replace("UnitData","WeaponData"),src))
        self.assertEqual([x.get("value") for x in root.iter("Period")], ["2.4106","1"])

    def test_havens_fall_excludes_black_fog(self):
        from slay_upstream130 import coop_exclusions
        for race in ("Terran","Zerg","Protoss"):
            self.assertIn("coop_black_fog", coop_exclusions(f"Haven's Fall ({race})"))
        self.assertNotIn("coop_black_fog", coop_exclusions("Safe Haven"))

    def test_ground_boss_chassis_only(self):
        for path, uid in cache._GROUND_BOSSES.items():
            src = (f'<Catalog><CUnit id="{uid}"><Mover value="Fly"/>'
                   '<PlaneArray index="Air" value="1"/><Collide index="Land2" value="0"/>'
                   '</CUnit><CUnit id="Support"><Mover value="Fly"/></CUnit></Catalog>')
            root = ET.fromstring(cache._ground_boss(path, src.encode()))
            boss = root.find('CUnit')
            self.assertEqual(boss.find('Mover').get('value'), 'Ground')
            self.assertEqual(boss.find("PlaneArray[@index='Air']").get('value'), '0')
            self.assertEqual([x.get('value') for x in boss.findall('Collide')], ['1'] * 3)
            self.assertEqual(root.find("CUnit[@id='Support']/Mover").get('value'), 'Fly')

    def test_protocol(self):
        ctx = NS(slay_config={})
        self.assertIn(b.COURT, s.EFFECT_BANK_BITS)
        for mid in (49,180,181,29):
            row = dict(boss=True,mission_id=mid,mutators=[b.MAD,b.COURT])
            with patch.object(s, "node", return_value=row), patch.object(s,"enabled",return_value=True), patch.object(s,"state_ready",return_value=False), patch.object(s,"_test_override_for_mission",return_value={"effects":[],"clear":False}):
                self.assertEqual(b.native_command(s,ctx,mid), "?SlayBossFactors 1 1" + (" 1" if mid!=29 else ""))

    def test_hyperion(self):
        data=cache._reckoning_member("Base.SC2Data/GameData/UnitData.xml", b'<Catalog><CUnit id="HyperionKorhal"><LifeMax value="5000"/></CUnit></Catalog>')
        root=ET.fromstring(data)
        for key in ("HyperionKorhal","Hyperion"):
            unit=root.find(f"CUnit[@id='{key}']")
            self.assertEqual({x.get("index") for x in unit.findall("Attributes") if x.get("value")=="1"},{"Heroic","MapBoss"})
        self.assertEqual(root.find("CUnit/LifeMax").get("value"),"5000")

    def test_palace_assets(self):
        members = dict(cache._palace_members())
        catalogs = {path.stem: ET.parse(path) for path in members.values() if path.suffix == ".xml"}
        models = catalogs["ModelData"].findall("CModel/Model")
        self.assertEqual(len(models), 2)
        for model in models:
            path = members["Base.SC2Assets/" + model.get("value").replace(chr(92), "/")]
            self.assertGreater(path.stat().st_size, 1024)
        rank = catalogs["BehaviorData"].find("CBehaviorVeterancy[@id='SpirePalaceRank']")
        levels = rank.findall("VeterancyLevelArray")
        self.assertEqual(len(levels), 6)
        for locale in ("zhCN", "enUS"):
            strings = (cache._PALACE / (locale + ".txt")).read_text("utf8")
            self.assertIn(levels[-1].get("RankNameSchema") + "=", strings)
            for unit in ("SpireWhiteStar", "SpirePalaceRelay"):
                self.assertIn("Unit/Name/" + unit + "=", strings)

    def test_white_star_scale_is_exclusive_to_its_battlefield_model(self):
        members = dict(cache._palace_members())
        def catalog(kind):
            return ET.parse(members[f"Base.SC2Data/GameData/{kind}Data.xml"])
        models = catalog("Model")
        actor = catalog("Actor").find("CActorUnit[@unitName='SpireWhiteStar']")
        self.assertEqual(actor.find("Model").get("value"), "SpireWhiteStar")
        self.assertEqual(actor.find("PortraitModel").get("value"), "ArcturusPortrait")
        self.assertEqual(actor.find("BarOffset").get("value"), "98")
        self.assertEqual(actor.find("BarWidth").get("value"), "160")
        model = models.find("CModel[@id='SpireWhiteStar']")
        for field in ("ScaleMax", "ScaleMin"):
            self.assertEqual(float(model.find(field).get("value")), 1.15 * 1.25)
            self.assertIsNone(models.find("CModel[@id='SpirePalaceOdin']/" + field))
        ship = catalog("Unit").find("CUnit[@id='SpireWhiteStar']")
        self.assertEqual(ship.get("parent"), "AP_DukesRevenge")
        for attr, value in (("Radius", "2"), ("LifeMax", "6400"), ("LifeArmor", "4"),
                            ("Speed", "2.4"), ("Sight", "15")):
            self.assertEqual(ship.find(attr).get("value"), value)

    def test_palace_units(self):
        root = ET.fromstring(cache._reckoning_member("Base.SC2Data/GameData/UnitData.xml", b"<Catalog/>"))
        for key in ("SpireWhiteStar", "SpirePalaceRelay"):
            self.assertEqual(len(root.findall(f"CUnit[@id='{key}']")), 1)
        self.assertIsNone(root.find("CUnit[@id='Odin']"))

    def test_landing_defense(self):
        data = b'<Catalog><CUnit id="HyperionKorhal"><Speed value="0"/><WeaponArray index="0" removed="1"/><WeaponArray index="1" removed="1"/></CUnit></Catalog>'
        root = ET.fromstring(cache._reckoning_member("Base.SC2Data/GameData/UnitData.xml", data))
        ship = root.find("CUnit[@id='HyperionKorhal']")
        self.assertEqual([n.get("Link") for n in ship.findall("WeaponArray")], ["AP_PS_Hyperion3", "AP_PS_HyperionAir"])
        self.assertEqual(ship.find("Speed").get("value"), "0")
        self.assertIsNotNone(ship.find("AbilArray[@Link='AP_PS_HyperionYamatoSpecial']"))
        self.assertIsNone(root.find("CUnit[@id='Hyperion']/WeaponArray"))

    def test_palace_rank_frames(self):
        layout = ET.parse(cache._PALACE.parent / 'slay_mengsk_layout/APRogueIronNestStatus.SC2Layout')
        catalog = ET.parse(cache._PALACE / 'Base.SC2Data/GameData/ActorData.xml')
        for name in ('Odin', 'SpireWhiteStar'):
            link = catalog.find(f"CActorUnit[@id='{name}']/CustomUnitStatusFrame").get('value')
            frame = layout.find("Frame[@name='%s']" % link.split('/')[1])
            if name == "Odin":
                self.assertTrue(frame.find("./Frame[@name='UnitIcon']/Texture").get("val").endswith("Icon_Thor"))
                parent = frame.get("template").split("/")[1]
                frame = layout.find(f"Frame[@name='{parent}']")
            self.assertIsNotNone(frame.find(".//When[@Rank='6']"))
            self.assertIsNotNone(frame.find(".//Frame[@name='Star5']"))

    def test_palace_impacts_and_icons(self):
        gd = cache._PALACE / 'Base.SC2Data/GameData'
        effects = ET.parse(gd / 'EffectData.xml')
        actors = ET.parse(gd / 'ActorData.xml')
        for key in ('SpireCourtRift', 'SpireCourtSiege', 'SpireCourtAftershock'):
            effect = effects.find(f"CEffectCreatePersistent[@id='{key}']")
            self.assertEqual(effect.find('WhichLocation').get('Value'), 'TargetPoint')
            self.assertIsNotNone(actors.find(f"CActorModel/On[@Terms='Effect.{key}.Start; At Effect']"))
            if key != 'SpireCourtAftershock':
                self.assertEqual(effect.find('ExpireEffect').get('value'), 'SpireCourtAftershock')
        for behavior in ET.parse(gd / 'BehaviorData.xml').getroot():
            self.assertTrue(behavior.find('InfoIcon').get('value').endswith('.dds'))
            for locale in ('zhCN', 'enUS'):
                self.assertIn(behavior.find('Tooltip').get('value') + '=', (cache._PALACE / (locale+'.txt')).read_text('utf8'))
